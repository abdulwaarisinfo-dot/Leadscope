import csv
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..scope import uid_of, user_db
from ..models import Activity, Lead
from ..schemas import ActionIn, FitFeedbackIn, ImportResult, LeadCreate, LeadDetail, LeadOut, LeadPatch
from ..services import pipeline
from ..services.analysis import canonical_linkedin, enrich_lead, submit_analysis
from ..services.apollo import ApolloError
from ..services.csv_import import parse_csv
from ..services.serialize import lead_detail, lead_out
from ..services.settings_store import effective
from ..services.website import normalize_url

router = APIRouter(prefix="/api/leads", tags=["leads"])

MAX_CSV_BYTES = 2_000_000


def _get(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None or lead.user_id != uid_of(db):
        raise HTTPException(404, "Lead not found")
    return lead


def _find_duplicate(db: Session, linkedin_url: str, email: str) -> Lead | None:
    conds = []
    if linkedin_url:
        conds.append(Lead.linkedin_url == linkedin_url)
    if email:
        conds.append(Lead.email == email)
    if not conds:
        return None
    return db.scalars(select(Lead).where(or_(*conds))).first()


def _new_lead(db: Session, cfg, **fields) -> Lead:
    lead = Lead(**fields)
    lead.analysis_status = "running"
    db.add(lead)
    db.flush()
    db.add(Activity(lead_id=lead.id, kind="created", note=f"Added from {lead.source}"))
    pipeline.refresh(lead, cfg)
    return lead


# ---------- collection ----------


@router.get("", response_model=list[LeadOut])
def list_leads(q: str = "", stage: str = "", limit: int = 500, db: Session = Depends(user_db)):
    stmt = select(Lead).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(min(limit, 1000))
    if stage:
        stmt = stmt.where(Lead.stage == stage)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Lead.full_name.ilike(like), Lead.company_name.ilike(like), Lead.email.ilike(like), Lead.job_title.ilike(like))
        )
    return [lead_out(lead) for lead in db.scalars(stmt)]


@router.post("", response_model=LeadDetail, status_code=201)
def create_lead(body: LeadCreate, db: Session = Depends(user_db)):
    text = body.profile_text.strip()
    linkedin = canonical_linkedin(body.linkedin_url)
    email = body.email.strip().lower()
    if not (len(text) >= 15 or (body.full_name.strip() and body.company_name.strip()) or linkedin):
        raise HTTPException(422, "Paste the profile text, or add a name and company, or a LinkedIn URL.")
    website = normalize_url(body.company_website) if body.company_website.strip() else ""
    if body.company_website.strip() and not website:
        raise HTTPException(422, "The company website does not look like a web address.")
    dup = _find_duplicate(db, linkedin, email)
    if dup:
        raise HTTPException(409, f"Already in your list: {dup.full_name or dup.linkedin_url or dup.email} (lead {dup.id}).")

    cfg = effective(db)
    lead = _new_lead(
        db,
        cfg,
        source="paste",
        profile_text=text,
        linkedin_url=linkedin,
        company_website=website,
        full_name=body.full_name.strip(),
        job_title=body.job_title.strip(),
        company_name=body.company_name.strip(),
        email=email,
        notes=body.notes.strip(),
        want_enrich=bool(body.enrich and cfg.apollo_api_key and not email),
    )
    db.commit()
    submit_analysis(lead.id)
    db.refresh(lead)
    return lead_detail(lead)


@router.post("/import", response_model=ImportResult)
async def import_csv(
    file: UploadFile = File(...),
    analyze: bool = Form(True),
    enrich: bool = Form(False),
    db: Session = Depends(user_db),
):
    raw = await file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(413, "That file is too large. Keep it under 2 MB or split it up.")
    rows, problems = parse_csv(raw)
    if not rows:
        raise HTTPException(422, problems[0] if problems else "No usable rows found in that file.")

    cfg = effective(db)
    created, dups, empty = [], 0, 0
    seen_links: set[str] = set()
    seen_emails: set[str] = set()
    for r in rows:
        linkedin = canonical_linkedin(r["linkedin_url"])
        email = r["email"].strip().lower()
        if (linkedin and linkedin in seen_links) or (email and email in seen_emails) or _find_duplicate(db, linkedin, email):
            dups += 1
            continue
        seen_links.add(linkedin) if linkedin else None
        seen_emails.add(email) if email else None
        website = normalize_url(r["company_website"]) if r["company_website"] else ""
        lead = _new_lead(
            db,
            cfg,
            source="csv",
            full_name=r["full_name"],
            job_title=r["job_title"],
            company_name=r["company_name"],
            company_website=website,
            linkedin_url=linkedin,
            email=email,
            phone=r["phone"],
            location=r["location"],
            profile_text=r["profile_text"],
            want_enrich=bool(enrich and cfg.apollo_api_key and not email),
        )
        if not analyze:
            lead.analysis_status = "none"
        created.append(lead.id)
    db.commit()
    if analyze:
        for lead_id in created:
            submit_analysis(lead_id)
    return ImportResult(created=len(created), skipped_duplicates=dups, skipped_empty=empty, errors=problems)


@router.post("/analyze-pending")
def analyze_pending(limit: int = 25, db: Session = Depends(user_db)):
    leads = list(db.scalars(select(Lead).where(Lead.analysis_status.in_(("none", "failed"))).order_by(Lead.id).limit(min(limit, 100))))
    for lead in leads:
        lead.analysis_status, lead.analysis_error = "running", ""
    db.commit()
    for lead in leads:
        submit_analysis(lead.id)
    return {"started": len(leads)}


_SAFE = ("=", "+", "-", "@", "\t", "\r")


def _cell(value) -> str:
    s = "" if value is None else str(value)
    return "'" + s if s.startswith(_SAFE) else s


@router.get("/export.csv")
def export_csv(db: Session = Depends(user_db)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        ["Name", "Title", "Company", "Website", "Email", "Phone", "LinkedIn", "Stage", "Fit score", "Why it fits", "How to reach", "What to offer", "First message", "Follow-up 1", "Follow-up 2", "Follow-up 3", "Next action", "Next action date"]
    )
    for lead in db.scalars(select(Lead).order_by(Lead.created_at.desc())):
        a = lead.analysis or {}
        fus = [f.get("body", "") for f in a.get("follow_ups", [])] + ["", "", ""]
        w.writerow(
            [_cell(v) for v in (
                lead.full_name, lead.job_title, lead.company_name, lead.company_website, lead.email, lead.phone,
                lead.linkedin_url, lead.stage, a.get("fit_score", ""), a.get("why_fit", ""), a.get("approach", ""),
                a.get("offer", ""), (a.get("first_message") or {}).get("body", ""), fus[0], fus[1], fus[2],
                pipeline.action_label(lead), lead.next_action_at.date().isoformat() if lead.next_action_at else "",
            )]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="leads.csv"'},
    )


# ---------- single lead ----------


@router.get("/{lead_id}", response_model=LeadDetail)
def read_lead(lead_id: int, db: Session = Depends(user_db)):
    return lead_detail(_get(db, lead_id))


@router.patch("/{lead_id}", response_model=LeadDetail)
def update_lead(lead_id: int, body: LeadPatch, db: Session = Depends(user_db)):
    lead = _get(db, lead_id)
    data = body.model_dump(exclude_unset=True)
    analysis = data.pop("analysis", None)
    if "linkedin_url" in data:
        data["linkedin_url"] = canonical_linkedin(data["linkedin_url"] or "")
    if "email" in data:
        data["email"] = (data["email"] or "").strip().lower()
    if "company_website" in data and data["company_website"]:
        data["company_website"] = normalize_url(data["company_website"]) or lead.company_website
    for key, value in data.items():
        setattr(lead, key, (value or "").strip() if isinstance(value, str) else value)
    if analysis is not None and lead.analysis_status == "done":
        lead.analysis = analysis
    pipeline.refresh(lead, effective(db))
    db.commit()
    db.refresh(lead)
    return lead_detail(lead)


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: int, db: Session = Depends(user_db)):
    db.delete(_get(db, lead_id))
    db.commit()


@router.post("/{lead_id}/analyze", response_model=LeadDetail)
def reanalyze(lead_id: int, db: Session = Depends(user_db)):
    lead = _get(db, lead_id)
    if lead.analysis_status == "running":
        raise HTTPException(409, "Analysis is already running.")
    lead.analysis_status, lead.analysis_error = "running", ""
    db.commit()
    submit_analysis(lead.id)
    db.refresh(lead)
    return lead_detail(lead)


@router.put("/{lead_id}/fit-feedback", response_model=LeadDetail)
def fit_feedback(lead_id: int, body: FitFeedbackIn, db: Session = Depends(user_db)):
    """The user's verdict on the AI's score. Later analyses use recent verdicts as calibration examples."""
    lead = _get(db, lead_id)
    lead.fit_feedback = body.verdict
    lead.fit_feedback_note = body.note.strip() if body.verdict else ""
    db.commit()
    db.refresh(lead)
    return lead_detail(lead)


@router.post("/{lead_id}/enrich", response_model=LeadDetail)
def find_email(lead_id: int, db: Session = Depends(user_db)):
    lead = _get(db, lead_id)
    cfg = effective(db)
    if not cfg.apollo_api_key:
        raise HTTPException(422, "Add your Apollo API key in Settings first.")
    try:
        enrich_lead(db, lead, cfg)
    except ApolloError as e:
        raise HTTPException(422, str(e)) from e
    note = {"found": "Email found with Apollo", "not_found": "Apollo had no email for this person"}.get(lead.enrich_status, "Apollo lookup finished")
    db.add(Activity(lead_id=lead.id, kind="enriched", note=note))
    pipeline.refresh(lead, cfg)
    db.commit()
    db.refresh(lead)
    return lead_detail(lead)


@router.post("/{lead_id}/actions", response_model=LeadDetail)
def act(lead_id: int, body: ActionIn, db: Session = Depends(user_db)):
    lead = _get(db, lead_id)
    try:
        note = pipeline.apply_action(lead, body.action, effective(db), body.days)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    db.add(Activity(lead_id=lead.id, kind=body.action, note=note))
    db.commit()
    db.refresh(lead)
    return lead_detail(lead)
