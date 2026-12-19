"""Fit score, computed in code from graded criteria so the same evidence gives the same score.

The model grades each criterion (strong / partial / weak / unknown) and quotes its evidence.
It does not pick the number. Weights, caps and confidence live here, where they can be read and tested.
"""

from __future__ import annotations

WEIGHTS = {"industry": 20, "role": 25, "need": 30, "size": 10, "region": 5, "timing": 10}
LEVEL_VALUE = {"strong": 1.0, "partial": 0.55, "weak": 0.1, "unknown": 0.35}
LABELS = {
    "industry": "Industry",
    "role": "Right person",
    "need": "Real need",
    "size": "Company size",
    "region": "Region",
    "timing": "Reason to act now",
}


def applicable(icp: dict | None) -> list[str]:
    """Criteria the user has actually defined. Need and timing always apply."""
    icp = icp or {}
    keys = ["need", "timing"]
    if icp.get("industries"):
        keys.append("industry")
    if icp.get("roles"):
        keys.append("role")
    if icp.get("company_size"):
        keys.append("size")
    if icp.get("regions"):
        keys.append("region")
    return [k for k in WEIGHTS if k in keys]


def _matches(hit: str, disqualifiers: list[str]) -> bool:
    h = (hit or "").strip().lower()
    return bool(h) and any(h in d.lower() or d.lower() in h for d in disqualifiers if d.strip())


def compute(scorecard: list[dict], icp: dict | None, disqualifier_hit: str = "", prospect_type: str = "", peer_evidence: str = "", disqualifier_evidence: str = "") -> dict | None:
    """Returns score, label, confidence, notes and the graded rows, or None if the model gave no scorecard."""
    graded = {c["key"]: c for c in scorecard if c.get("key") in WEIGHTS}
    if not graded:
        return None
    keys = applicable(icp)
    total = sum(WEIGHTS[k] for k in keys)
    level = {k: graded.get(k, {}).get("level", "unknown") for k in keys}
    got = sum(WEIGHTS[k] * LEVEL_VALUE.get(level[k], 0.35) for k in keys)
    score = round(100 * got / total)
    notes: list[str] = []

    if level["need"] == "unknown":
        if score > 64:
            score = 64
        notes.append("No direct evidence of a problem you solve, so this cannot rate as a strong lead.")
    elif level["need"] == "weak":
        score = min(score, 49)
        notes.append("Nothing suggests they have the problem you solve.")
    if "role" in level and level["role"] == "weak":
        score = min(score, 59)
        notes.append("This person is probably not the one who decides. Look for the right contact.")
    if _matches(disqualifier_hit, (icp or {}).get("disqualifiers", [])):
        score = min(score, 25)
        notes.append(f"Matches a poor-fit sign you listed: {disqualifier_hit.strip()}.")
        if disqualifier_evidence:
            notes.append(f'Their words: "{disqualifier_evidence.strip()}"')

    if prospect_type == "peer":
        score = min(score, 30)
        notes.append("Peer, not a buyer: they sell what you sell. Treat as a possible referral or partner, not a client.")
        if peer_evidence:
            notes.append(f'Their words: "{peer_evidence.strip()}"')

    known = sum(WEIGHTS[k] for k in keys if level[k] != "unknown")
    share = known / total
    confidence = "high" if share >= 0.7 else "medium" if share >= 0.45 else "low"
    label = "strong" if score >= 70 else "possible" if score >= 40 else "weak"

    rows = [
        {"key": k, "label": LABELS[k], "level": level[k], "note": (graded.get(k, {}).get("note") or "").strip(), "weight": WEIGHTS[k]}
        for k in keys
    ]
    return {"score": score, "label": label, "confidence": confidence, "notes": notes, "rows": rows}
