"""Lead analysis: enrich, read the company site, ask the AI, save the result."""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal
from ..models import Activity, BusinessProfile, Lead
from ..schemas import ICP, Analysis, Criterion, ProfileIn
from . import demo, pipeline, prompts
from .apollo import ApolloError, ApolloResult, match_person
from .llm import LLMError, generate_json
from .settings_store import EffectiveConfig, effective
from .website import SiteSnapshot, WebsiteError, normalize_url, read_company_site

log = logging.getLogger("leadscope")
executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analysis")
URL_RE = re.compile(r"https?://[^\s)>\]\"']+|(?<![@\w.])www\.[^\s)>\]\"']+", re.I)


# ---------- helpers ----------


def canonical_linkedin(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", url, re.I)
    if m:
        return f"https://www.linkedin.com/in/{m.group(1).lower()}"
    return url


# Links that appear on profiles but are never the company's own site (job posts, socials, file hosts).
NOT_COMPANY_SITES = (
    "linkedin.com", "greenhouse.io", "lever.co", "workable.com", "ashbyhq.com", "smartrecruiters.com",
    "myworkdayjobs.com", "indeed.com", "glassdoor.com", "bamboohr.com", "recruitee.com", "rozee.pk",
    "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "youtu.be", "tiktok.com",
    "wa.me", "whatsapp.com", "calendly.com", "bit.ly", "drive.google.com", "docs.google.com",
    "github.com", "medium.com", "linktr.ee",
)


def _is_company_site(url: str) -> bool:
    host = (urlparse(url if "//" in url else "//" + url).hostname or "").lower()
    return not any(host == d or host.endswith("." + d) for d in NOT_COMPANY_SITES)


PLACEHOLDER_RE = re.compile(r"\[[^\]\n]{2,60}\]")


def website_from_text(text: str) -> str:
    for m in URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,;")
        if not _is_company_site(url):
            continue
        norm = normalize_url(url)
        if norm:
            return norm
    return ""


def get_profile(db: Session) -> BusinessProfile:
    profile = db.get(BusinessProfile, 1)
    if profile is None:
        profile = BusinessProfile(id=1, icp={}, services=[])
        db.add(profile)
        db.commit()
    return profile


def _domain(url: str) -> str:
    host = urlparse(normalize_url(url) or "").hostname or ""
    return host.removeprefix("www.")


# ---------- Apollo ----------


def enrich_lead(db: Session, lead: Lead, cfg: EffectiveConfig) -> ApolloResult | None:
    """Look up the work email. Raises ApolloError so callers can show a clear message."""
    parts = (lead.full_name or "").split()
    result = match_person(
        cfg.apollo_api_key,
        first_name=parts[0] if parts else "",
        last_name=" ".join(parts[1:]) if len(parts) > 1 else "",
        domain=_domain(lead.company_website),
        organization_name=lead.company_name,
        linkedin_url=lead.linkedin_url,
    )
    if result is None:
        lead.enrich_status = "not_found"
        return None
    lead.enrich_status = "found" if (result.email or result.phone) else "not_found"
    lead.email = lead.email or result.email
    lead.phone = lead.phone or result.phone
    lead.full_name = lead.full_name or result.name
    lead.job_title = lead.job_title or result.title
    lead.company_name = lead.company_name or result.company
    lead.company_website = lead.company_website or result.website
    lead.location = lead.location or result.location
    lead.linkedin_url = lead.linkedin_url or canonical_linkedin(result.linkedin_url)
    if len((lead.profile_text or "").strip()) < 40:
        # URL-only lead: give the AI what Apollo knows, clearly labelled as such.
        bits = [
            f"{result.name or lead.full_name}, {result.title} at {result.company}".strip(", "),
            result.headline,
            f"Location: {result.location}" if result.location else "",
            f"Industry: {result.industry}" if result.industry else "",
            f"Company size: about {result.company_size} employees" if result.company_size else "",
            f"About the company: {result.company_about}" if result.company_about else "",
        ]
        lead.profile_text = "Details from Apollo (no profile text was pasted):\n" + "\n".join(b for b in bits if b)
    return result


def _maybe_enrich(db: Session, lead: Lead, cfg: EffectiveConfig) -> str:
    if not (lead.want_enrich and cfg.apollo_api_key) or lead.email or lead.enrich_status != "none":
        return ""
    can_match = lead.linkedin_url or (lead.full_name and (lead.company_website or lead.company_name))
    if not can_match:
        return ""
    try:
        res = enrich_lead(db, lead, cfg)
    except ApolloError as e:
        lead.enrich_status = "failed"
        log.warning("Apollo enrichment failed for lead %s: %s", lead.id, e)
        return f"Apollo lookup failed: {e}"
    if res and (res.email or res.title or res.name):
        return f"Apollo match: title {res.title or 'unknown'}, company {res.company or 'unknown'}, email {'found' if res.email else 'not found'}."
    return "Apollo had no match for this person."


# ---------- AI ----------


def _validated(cfg: EffectiveConfig, system: str, user: str, model: type[BaseModel]):
    last: Exception | None = None
    for _ in range(2):
        try:
            return model.model_validate(generate_json(cfg, system, user))
        except (ValidationError, LLMError) as e:
            last = e
            if isinstance(e, LLMError) and "key" in str(e).lower():
                break  # no point retrying an auth problem
    if isinstance(last, ValidationError):
        raise LLMError("The AI reply was incomplete. Try again.") from last
    raise last  # type: ignore[misc]


VERDICT_TEXT = {"high": "scored TOO HIGH", "right": "scored RIGHT", "low": "scored TOO LOW"}


def calibration_examples(db: Session, lead: Lead, limit: int = 8) -> list[str]:
    """The user's own verdicts on earlier scores, newest first, so the model learns their standard."""
    rows = (
        db.query(Lead)
        .filter(Lead.id != lead.id, Lead.fit_feedback != "", Lead.analysis_status == "done")
        .order_by(Lead.updated_at.desc())
        .limit(limit)
        .all()
    )
    out = []
    for r in rows:
        a = r.analysis or {}
        who = ", ".join(x for x in (r.job_title, r.company_name) if x) or "a prospect"
        line = f"- {who}: {a.get('summary', '')[:140]} Score {a.get('fit_score', '?')}; the user said it {VERDICT_TEXT.get(r.fit_feedback, '')}."
        if r.fit_feedback_note.strip():
            line += f" Their reason: {r.fit_feedback_note.strip()[:200]}"
        out.append(line)
    return out


def apply_scoring(result: Analysis, profile: BusinessProfile) -> None:
    """Replace the model's guessed score with the one computed from its graded criteria."""
    from . import scoring

    computed = scoring.compute([c.model_dump() for c in result.scorecard], profile.icp or {}, result.disqualifier_hit, result.prospect_type)
    if computed is None:
        return  # no scorecard (demo or an old-style answer): keep the model's own score
    result.fit_score = computed["score"]
    result.fit_label = computed["label"]
    result.confidence = computed["confidence"]
    result.score_notes = computed["notes"]
    result.scorecard = [Criterion(**row) for row in computed["rows"]]


def run_analysis(lead_id: int) -> None:
    db = SessionLocal()
    try:
        lead = db.get(Lead, lead_id)
        if lead is None:
            return
        cfg = effective(db)
        profile = get_profile(db)
        lead.analysis_status, lead.analysis_error = "running", ""
        db.commit()

        apollo_note = _maybe_enrich(db, lead, cfg)

        site: SiteSnapshot | None = None
        site_error = ""
        url = lead.company_website or website_from_text(lead.profile_text)
        if url:
            try:
                site = read_company_site(url)
                lead.company_website = lead.company_website or site.url
            except (WebsiteError, httpx.HTTPError) as e:
                site_error = str(e) or "The website could not be read."

        if not (len((lead.profile_text or "").strip()) >= 40 or lead.job_title or lead.company_name):
            if not cfg.apollo_api_key:
                why = "There is nothing to analyze yet. Paste the profile text, or add an Apollo key in Settings so a LinkedIn link is enough."
            else:
                why = "Apollo could not find this person, so there is nothing to analyze. Paste their profile text instead."
            lead.analysis_status, lead.analysis_error = "failed", why
            pipeline.refresh(lead, cfg)
            db.add(Activity(lead_id=lead.id, kind="analysis_failed", note=why))
            db.commit()
            return

        try:
            if cfg.llm_configured:
                result = _validated(
                    cfg,
                    prompts.ANALYSIS_SYSTEM,
                    prompts.analysis_user(profile, lead, site.text if site else "", apollo_note, calibration_examples(db, lead)),
                    Analysis,
                )
                result.demo = False
                apply_scoring(result, profile)
            else:
                result = Analysis.model_validate(demo.demo_analysis(profile, lead, site))
        except LLMError as e:
            lead.analysis_status, lead.analysis_error = "failed", str(e)
            pipeline.refresh(lead, cfg)
            db.add(Activity(lead_id=lead.id, kind="analysis_failed", note=str(e)))
            db.commit()
            return

        left = sorted({m for t in (result.first_message.body, result.linkedin_message) for m in PLACEHOLDER_RE.findall(t or "")})
        if left:
            result.data_gaps.append(
                "The message still has blanks to fill in: " + ", ".join(left[:4]) + ". Add them under Your outreach in the business profile."
            )

        if site_error:
            result.data_gaps.append(f"Company website could not be read: {site_error}")
        elif not url:
            result.data_gaps.append("No company website was found, so this is based on the profile alone.")

        ex = result.extracted
        lead.full_name = lead.full_name or ex.full_name
        lead.job_title = lead.job_title or ex.job_title
        lead.company_name = lead.company_name or ex.company_name
        lead.location = lead.location or ex.location
        if not lead.company_website and ex.company_website:
            lead.company_website = normalize_url(ex.company_website)

        # If the name only became known now, try the email lookup once more.
        _maybe_enrich(db, lead, cfg)

        lead.analysis = result.model_dump()
        lead.analysis_status = "done"
        pipeline.refresh(lead, cfg)
        db.add(Activity(lead_id=lead.id, kind="analyzed", note="Demo analysis" if result.demo else "AI analysis complete"))
        db.commit()
    except Exception as e:  # never leave a lead stuck on "running"
        log.exception("Analysis crashed for lead %s", lead_id)
        db.rollback()
        lead = db.get(Lead, lead_id)
        if lead:
            lead.analysis_status, lead.analysis_error = "failed", "Something went wrong while analyzing. Try again."
            db.commit()
    finally:
        db.close()


def submit_analysis(lead_id: int) -> None:
    if get_settings().analyze_inline:
        run_analysis(lead_id)
    else:
        executor.submit(run_analysis, lead_id)


# ---------- Business profile ----------


class BusinessResult(BaseModel):
    business_name: str = ""
    what_we_do: str = ""
    services: list[str] = []
    tone: str = "Direct, warm, short. No hype."
    offer_notes: str = ""
    icp: ICP = ICP()


def analyze_business(db: Session, website_url: str, description: str) -> tuple[ProfileIn, bool, list[str]]:
    cfg = effective(db)
    notes: list[str] = []
    site: SiteSnapshot | None = None
    url = normalize_url(website_url)
    if website_url and not url:
        raise ValueError("That does not look like a website address.")
    if url:
        try:
            site = read_company_site(url)
        except (WebsiteError, httpx.HTTPError) as e:
            notes.append(f"Could not read the website ({e}). Describe your business below instead.")
            if not description.strip():
                raise ValueError(notes[-1]) from e
    if not url and not description.strip():
        raise ValueError("Enter your website address or describe your business.")

    if cfg.llm_configured:
        result = _validated(cfg, prompts.BUSINESS_SYSTEM, prompts.business_user(site.text if site else "", description, url), BusinessResult)
        is_demo = False
    else:
        result = BusinessResult.model_validate(demo.demo_business(site, description, url))
        is_demo = True
        notes.append(demo.DEMO_NOTE + " Fill in the fields below by hand.")
    out = ProfileIn(**result.model_dump(), website_url=(site.url if site else url))
    return out, is_demo, notes
