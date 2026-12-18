from fastapi import APIRouter, Depends, HTTPException

from .. import security
from ..scope import user_db
from ..store import Db
from ..schemas import ProfileAnalyzeIn, ProfileAnalyzeOut, ProfileIn, ProfileOut, SuggestIn, SuggestOut
from ..services.analysis import analyze_business, get_profile, suggest_terms
from ..services.llm import LimitReached, LLMError

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_profile(db: Db = Depends(user_db)):
    return get_profile(db)


@router.put("", response_model=ProfileOut)
def save_profile(body: ProfileIn, db: Db = Depends(user_db)):
    profile = get_profile(db)
    data = body.model_dump()
    for key, value in data.items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    return profile


@router.post("/suggest", response_model=SuggestOut)
def suggest(body: SuggestIn, db: Db = Depends(user_db)):
    security.throttle(f"suggest:{db.require_uid()}", limit=40, window=60)
    try:
        return suggest_terms(db, body)
    except LLMError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/analyze", response_model=ProfileAnalyzeOut)
def analyze(body: ProfileAnalyzeIn, db: Db = Depends(user_db)):
    try:
        profile, suggestions, demo, notes, read = analyze_business(db, body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except LimitReached as e:
        raise HTTPException(429, str(e)) from e
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
    return ProfileAnalyzeOut(profile=profile, demo=demo, notes=notes, read=read, suggestions=suggestions)
