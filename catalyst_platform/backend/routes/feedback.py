from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from database import get_db, FeedbackRecord, CatalystRecord, ModelVersion
from pydantic import BaseModel
from datetime import datetime
import json

router = APIRouter()

RETRAIN_THRESHOLD = 5

class FeedbackInput(BaseModel):
    catalyst_id: str
    researcher_name: str
    measured_yield: float
    measured_selectivity: float
    measured_activity: float
    notes: str = ""

def compute_discrepancy(predicted: float, measured: float) -> dict:
    diff = abs(predicted - measured)
    return {
        "predicted": predicted,
        "measured": measured,
        "absolute_error": round(diff, 3),
        "status": "overestimated" if predicted > measured else "underestimated",
        "flag": diff > 0.2
    }

def mock_retrain(db: Session, feedback_count: int):
    latest = db.query(ModelVersion).order_by(ModelVersion.version.desc()).first()
    new_version = (latest.version + 1) if latest else 1
    db.add(ModelVersion(
        version=new_version,
        trained_at=datetime.utcnow(),
        data_points_used=feedback_count,
        trigger_reason=f"Threshold of {RETRAIN_THRESHOLD} entries reached"
    ))
    db.commit()
    return new_version

@router.post("/feedback")
def log_feedback(data: FeedbackInput, db: Session = Depends(get_db)):
    catalyst = db.query(CatalystRecord).filter_by(material_id=data.catalyst_id).first()
    if not catalyst:
        raise HTTPException(status_code=404, detail=f"Catalyst {data.catalyst_id} not found.")

    feedback = FeedbackRecord(
        catalyst_id=data.catalyst_id,
        researcher_name=data.researcher_name,
        measured_yield=data.measured_yield,
        measured_selectivity=data.measured_selectivity,
        measured_activity=data.measured_activity,
        notes=data.notes,
    )
    db.add(feedback)
    db.commit()

    discrepancies = {}
    flags = []

    if catalyst.predicted_activity:
        disc = compute_discrepancy(catalyst.predicted_activity, data.measured_activity)
        discrepancies["activity"] = disc
        if disc["flag"]:
            flags.append(f"Activity {disc['status']} by {disc['absolute_error']}")

    if catalyst.predicted_selectivity:
        disc = compute_discrepancy(catalyst.predicted_selectivity, data.measured_selectivity)
        discrepancies["selectivity"] = disc
        if disc["flag"]:
            flags.append(f"Selectivity {disc['status']} by {disc['absolute_error']}")

    hypothesis = None
    if flags:
        hypothesis = (
            f"Significant discrepancy detected for {catalyst.formula}. "
            f"Issues: {'; '.join(flags)}. "
            f"Possible cause: structural features may be underweighted in current model. "
            f"Recommended: vary metal loading or support composition."
        )

    total_feedback = db.query(FeedbackRecord).count()
    retrain_triggered = False
    new_model_version = None

    if total_feedback % RETRAIN_THRESHOLD == 0:
        new_model_version = mock_retrain(db, total_feedback)
        retrain_triggered = True

    return {
        "status": "logged",
        "catalyst_id": data.catalyst_id,
        "formula": catalyst.formula,
        "researcher": data.researcher_name,
        "discrepancy_analysis": discrepancies,
        "flags": flags,
        "hypothesis": hypothesis,
        "retrain_triggered": retrain_triggered,
        "new_model_version": new_model_version,
        "message": (
            f"Model retrained to version {new_model_version}."
            if retrain_triggered else
            f"{RETRAIN_THRESHOLD - (total_feedback % RETRAIN_THRESHOLD)} more entries needed to retrain."
        )
    }

@router.get("/feedback/summary")
def feedback_summary(db: Session = Depends(get_db)):
    feedbacks = db.query(FeedbackRecord).all()
    results = []

    for fb in feedbacks:
        catalyst = db.query(CatalystRecord).filter_by(material_id=fb.catalyst_id).first()
        results.append({
            "catalyst_id": fb.catalyst_id,
            "formula": catalyst.formula if catalyst else "unknown",
            "researcher": fb.researcher_name,
            "predicted_activity": catalyst.predicted_activity if catalyst else None,
            "measured_activity": fb.measured_activity,
            "predicted_selectivity": catalyst.predicted_selectivity if catalyst else None,
            "measured_selectivity": fb.measured_selectivity,
            "measured_yield": fb.measured_yield,
            "notes": fb.notes,
            "logged_at": fb.logged_at.isoformat(),
        })

    model_versions = db.query(ModelVersion).order_by(ModelVersion.version.desc()).all()

    return {
        "total_feedback": len(results),
        "feedback_entries": results,
        "model_versions": [
            {
                "version": mv.version,
                "trained_at": mv.trained_at.isoformat(),
                "data_points": mv.data_points_used,
            }
            for mv in model_versions
        ]
    }