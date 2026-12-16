from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..scope import uid_of, user_db
from ..models import Lead
from ..schemas import SettingsIn, SettingsOut
from ..services import pipeline
from ..services.llm import LLMError, generate_json
from ..services.settings_store import delete_value, effective, hint, set_value

router = APIRouter(prefix="/api/settings", tags=["settings"])


def build(db: Session) -> SettingsOut:
    cfg = effective(db)
    return SettingsOut(
        llm_provider=cfg.llm_provider,
        llm_model=cfg.llm_model,
        llm_configured=cfg.llm_configured,
        llm_key_hint=hint(cfg.llm_api_key),
        apollo_configured=bool(cfg.apollo_api_key),
        apollo_key_hint=hint(cfg.apollo_api_key),
        followup_gaps=cfg.followup_gaps,
        invite_check_days=cfg.invite_check_days,
        closeout_days=cfg.closeout_days,
        auth_required=True,
        credits_left=cfg.credits_left,
        uses_server_key=cfg.uses_server_key,
        demo_mode=not cfg.llm_configured,
    )


@router.get("", response_model=SettingsOut)
def get_settings_route(db: Session = Depends(user_db)):
    return build(db)


@router.put("", response_model=SettingsOut)
def update_settings(body: SettingsIn, db: Session = Depends(user_db)):
    provider = body.llm_provider if body.llm_provider is not None else effective(db).llm_provider
    if body.llm_provider is not None:
        set_value(db, "llm_provider", body.llm_provider)
    if body.llm_model is not None:
        if body.llm_model.strip():
            set_value(db, "llm_model", body.llm_model.strip())
        else:
            delete_value(db, "llm_model")
    if body.llm_api_key:
        if not provider:
            raise HTTPException(422, "Choose an AI provider before adding its key.")
        set_value(db, f"{provider}_api_key", body.llm_api_key.strip(), secret=True)
    if body.clear_llm_key and provider:
        delete_value(db, f"{provider}_api_key")
    if body.apollo_api_key:
        set_value(db, "apollo_api_key", body.apollo_api_key.strip(), secret=True)
    if body.clear_apollo_key:
        delete_value(db, "apollo_api_key")
    if body.followup_gaps is not None:
        set_value(db, "followup_gaps", ",".join(str(d) for d in body.followup_gaps))
    if body.invite_check_days is not None:
        set_value(db, "invite_check_days", str(body.invite_check_days))
    if body.closeout_days is not None:
        set_value(db, "closeout_days", str(body.closeout_days))
    db.commit()

    # Cadence changes apply to existing leads straight away.
    cfg = effective(db)
    for lead in db.scalars(select(Lead).where(Lead.stage.notin_(pipeline.TERMINAL))):
        pipeline.refresh(lead, cfg)
    db.commit()
    return build(db)


@router.post("/test-llm")
def test_llm(db: Session = Depends(user_db)):
    cfg = effective(db)
    if not cfg.llm_configured:
        raise HTTPException(422, "Add an AI provider and key first.")
    try:
        generate_json(cfg, 'Reply with the JSON object {"ok": true}.', "ping")
    except LLMError as e:
        raise HTTPException(422, str(e)) from e
    return {"ok": True, "provider": cfg.llm_provider, "model": cfg.llm_model}

