from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from database import get_db, CatalystRecord
import os, json, random
from dotenv import load_dotenv

load_dotenv()
router = APIRouter()

DOPANT_LIBRARY = {
    "Cu": ["Ce", "La", "Zr", "Ga", "Mn"],
    "Co": ["Mo", "K", "Mn", "La", "Ce"],
    "Fe": ["K", "Cu", "Mn", "La", "Cr"],
    "Ni": ["Cu", "Fe", "Co", "Zr", "Ce"],
    "Zn": ["Al", "Ga", "In", "Ce", "Zr"],
}

SUPPORT_SUBSTITUTIONS = {
    "ZnO": ["TiO2", "CeO2", "ZrO2"],
    "Al2O3": ["SiO2", "TiO2", "ZrO2"],
    "TiO2": ["ZrO2", "CeO2", "Al2O3"],
}

import re

def generate_structural_variants(base_formula: str, n: int = 4) -> list:
    elements = re.findall(r'[A-Z][a-z]?', base_formula)
    variants = []

    for element in elements:
        if element in DOPANT_LIBRARY:
            dopants = DOPANT_LIBRARY[element]
            chosen = random.sample(dopants, min(2, len(dopants)))
            for dopant in chosen:
                variants.append({
                    "formula": f"{base_formula}/{dopant}",
                    "modification": f"Added {dopant} as promoter",
                    "rationale": f"{dopant} improves oxygen vacancy formation on {element}-based catalysts."
                })

    seen = set()
    unique = []
    for v in variants:
        if v["formula"] not in seen:
            seen.add(v["formula"])
            unique.append(v)
        if len(unique) >= n:
            break

    return unique
def score_novel_candidate(source_catalyst: dict) -> dict:
    base_activity = source_catalyst.get("predicted_activity", 0.5)
    base_stability = source_catalyst.get("predicted_stability", 0.5)
    base_selectivity = source_catalyst.get("predicted_selectivity", 0.5)

    delta = random.uniform(-0.1, 0.15)
    return {
        "predicted_activity": round(min(1.0, max(0.0, base_activity + delta)), 3),
        "predicted_stability": round(min(1.0, max(0.0, base_stability + random.uniform(-0.05, 0.1))), 3),
        "predicted_selectivity": round(min(1.0, max(0.0, base_selectivity + random.uniform(-0.05, 0.12))), 3),
        "confidence": "medium",
    }
    
import google.generativeai as genai

def get_llm_proposals(top_catalysts: list, reaction: str) -> list:
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel("gemini-1.5-flash")

    catalyst_list = "\n".join(
        [f"- {c['formula']} (activity: {c['predicted_activity']}, stability: {c['predicted_stability']})"
         for c in top_catalysts[:3]]
    )

    prompt = f"""You are an expert heterogeneous catalyst chemist.

Target reaction: {reaction}

Top known catalysts:
{catalyst_list}

Propose exactly 3 novel catalyst compositions by modifying these known catalysts.
Respond ONLY as a JSON array, no markdown, no preamble:
[
  {{
    "formula": "...",
    "modification": "...",
    "rationale": "...",
    "expected_improvement": "slight|moderate|significant"
  }}
]"""

    try:
        response = model.generate_content(prompt)
        text = response.text.strip()
        text = text.replace("```json", "").replace("```", "").strip()
        return json.loads(text)
    except Exception as e:
        return []
@router.get("/generate")
def generate_novel_candidates(reaction: str, db: Session = Depends(get_db)):
    known = db.query(CatalystRecord).filter_by(
        reaction=reaction, source="materials_project"
    ).order_by(CatalystRecord.predicted_activity.desc()).limit(5).all()

    if not known:
        raise HTTPException(
            status_code=404,
            detail="No known catalysts found. Run /search first."
        )

    top_catalysts = [
        {
            "formula": c.formula,
            "predicted_activity": c.predicted_activity,
            "predicted_stability": c.predicted_stability,
            "predicted_selectivity": c.predicted_selectivity,
        }
        for c in known
    ]

    novel_candidates = []
    top = top_catalysts[0]

    rule_variants = generate_structural_variants(top["formula"], n=4)
    for i, variant in enumerate(rule_variants):
        scores = score_novel_candidate(top)
        candidate = {
            "material_id": f"novel_rule_{reaction}_{i}",
            "formula": variant["formula"],
            "source": "generated_rule_based",
            "modification": variant["modification"],
            "rationale": variant["rationale"],
            **scores
        }
        novel_candidates.append(candidate)

        existing = db.query(CatalystRecord).filter_by(
            material_id=candidate["material_id"]
        ).first()
        if not existing:
            db.add(CatalystRecord(
                material_id=candidate["material_id"],
                formula=candidate["formula"],
                source="generated",
                reaction=reaction,
                predicted_activity=scores["predicted_activity"],
                predicted_stability=scores["predicted_stability"],
                predicted_selectivity=scores["predicted_selectivity"],
                composition_details=json.dumps({
                    "modification": variant["modification"],
                    "rationale": variant["rationale"],
                })
            ))

    llm_proposals = get_llm_proposals(top_catalysts, reaction)
    for i, proposal in enumerate(llm_proposals):
        scores = score_novel_candidate(top)
        candidate = {
            "material_id": f"novel_llm_{reaction}_{i}",
            "formula": proposal["formula"],
            "source": "generated_llm",
            "modification": proposal.get("modification", ""),
            "rationale": proposal.get("rationale", ""),
            "expected_improvement": proposal.get("expected_improvement", "moderate"),
            **scores
        }
        novel_candidates.append(candidate)

        existing = db.query(CatalystRecord).filter_by(
            material_id=candidate["material_id"]
        ).first()
        if not existing:
            db.add(CatalystRecord(
                material_id=candidate["material_id"],
                formula=candidate["formula"],
                source="generated",
                reaction=reaction,
                predicted_activity=scores["predicted_activity"],
                predicted_stability=scores["predicted_stability"],
                predicted_selectivity=scores["predicted_selectivity"],
                composition_details=json.dumps({
                    "modification": proposal.get("modification", ""),
                    "rationale": proposal.get("rationale", ""),
                })
            ))

    db.commit()

    return {
        "reaction": reaction,
        "novel_candidates_count": len(novel_candidates),
        "generation_methods": ["rule_based", "gemini_llm"],
        "candidates": sorted(novel_candidates, key=lambda x: x["predicted_activity"], reverse=True)
    }
