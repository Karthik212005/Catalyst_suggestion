from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from database import get_db, CatalystRecord
import os, json
from dotenv import load_dotenv

load_dotenv()
router = APIRouter()

REACTION_ELEMENT_MAP = {
    "co2_to_methanol": ["Cu", "Zn", "Al", "Ce", "Zr"],
    "syngas_to_ethanol": ["Cu", "Co", "Rh", "Mo", "Fe"],
    "ethanol_to_jet": ["Cu", "Ni", "Co", "Zn", "Al"],
    "co2_hydrogenation": ["Cu", "Fe", "Co", "Ni", "Zn"],
}

REACTION_LABELS = {
    "co2_to_methanol": "CO2 + H2 → Methanol",
    "syngas_to_ethanol": "Syngas → Ethanol",
    "ethanol_to_jet": "Ethanol → Jet Fuel",
    "co2_hydrogenation": "CO2 Hydrogenation",
}

@router.get("/search")
def search_catalysts(reaction: str, db: Session = Depends(get_db)):
    if reaction not in REACTION_ELEMENT_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown reaction. Choose from: {list(REACTION_ELEMENT_MAP.keys())}"
        )

    api_key = os.getenv("MP_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="MP API key not configured.")

    elements = REACTION_ELEMENT_MAP[reaction]
    results = []

    try:
        from mp_api.client import MPRester
        with MPRester(api_key) as mpr:
            docs = mpr.materials.summary.search(
                elements=elements[:3],
                num_elements=(2, 4),
                fields=["material_id", "formula_pretty", "energy_above_hull",
                        "formation_energy_per_atom", "density"]
            )

            for doc in docs[:15]:
                stability = max(0.0, 1.0 - float(doc.energy_above_hull or 1.0))
                formation_e = float(doc.formation_energy_per_atom or 0)
                activity = round(max(0.1, min(1.0, 0.5 + abs(formation_e) * 0.1)), 3)
                selectivity = round(0.5 + stability * 0.3, 3)

                record = CatalystRecord(
                    material_id=doc.material_id,
                    formula=doc.formula_pretty,
                    source="materials_project",
                    reaction=reaction,
                    predicted_activity=activity,
                    predicted_stability=round(stability, 3),
                    predicted_selectivity=selectivity,
                    composition_details=json.dumps({
                        "energy_above_hull": doc.energy_above_hull,
                        "formation_energy_per_atom": doc.formation_energy_per_atom,
                        "density": doc.density,
                    })
                )

                existing = db.query(CatalystRecord).filter_by(
                    material_id=doc.material_id
                ).first()
                if not existing:
                    db.add(record)

                results.append({
                    "material_id": doc.material_id,
                    "formula": doc.formula_pretty,
                    "source": "materials_project",
                    "predicted_activity": activity,
                    "predicted_stability": round(stability, 3),
                    "predicted_selectivity": selectivity,
                })

        db.commit()

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

    return {
        "reaction": REACTION_LABELS.get(reaction),
        "total_retrieved": len(results),
        "catalysts": sorted(results, key=lambda x: x["predicted_activity"], reverse=True)
    }