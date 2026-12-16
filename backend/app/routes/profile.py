from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..scope import uid_of, user_db
from ..schemas import ProfileAnalyzeIn, ProfileAnalyzeOut, ProfileIn, ProfileOut
from ..services.analysis import analyze_business, get_profile
from ..services.llm import LLMError

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_profile(db: Session = Depends(user_db)):
    return get_profile(db)


@router.put("", response_model=ProfileOut)
def save_profile(body: ProfileIn, db: Session = Depends(user_db)):
    profile = get_profile(db)
    data = body.model_dump()
    for key, value in data.items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    return profile


@router.post("/analyze", response_model=ProfileAnalyzeOut)
def analyze(body: ProfileAnalyzeIn, db: Session = Depends(user_db)):
    try:
        profile, suggestions, demo, notes, read = analyze_business(db, body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
    return ProfileAnalyzeOut(profile=profile, demo=demo, notes=notes, read=read, suggestions=suggestions)
