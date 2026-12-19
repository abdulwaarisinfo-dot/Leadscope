"""Apify LinkedIn profile extraction: a LinkedIn profile URL in, normalized profile data out.

Runs the Apify Actor named in APIFY_ACTOR_ID (a name like user/actor, or its raw ID) through Apify's HTTP API with only the profile
link as input, under the field named by APIFY_INPUT_KEY (default "profileUrls"; some Actors use "urls").
The default, atomus/linkedin-profile-scraper, documents that it needs no LinkedIn account, login or cookies. Any Actor that takes
"profileUrls" and needs no login can be used instead. An Actor that wants LinkedIn cookies is rejected by Apify and the user gets
a clear explanation: this app never supplies cookies. The token comes from the server's environment only and is never stored,
sent to the browser or put in an error message.
"""

import json
import logging
import re
import time
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..config import Settings

log = logging.getLogger(__name__)
API = "https://api.apify.com/v2"
PROFILE_URL_RE = re.compile(r"^https?://([a-z]{2,3}\.)?linkedin\.com/in/([^/?#\s]+)", re.I)
MAX_RAW_BYTES = 60_000
POLL_SECONDS = 3.0

# Tests replace these; production uses the defaults.
_transport: httpx.BaseTransport | None = None
_sleep = time.sleep
_clock = time.monotonic


class ApifyError(Exception):
    """A message that is safe to show to the user."""


def configured(env: Settings) -> bool:
    """True when the server owner has turned the feature on by setting a token."""
    return bool(env.apify_api_token.strip())


@dataclass
class ProfileData:
    first_name: str = ""
    last_name: str = ""
    full_name: str = ""
    headline: str = ""
    job_title: str = ""
    company_name: str = ""
    employment: str = ""  # Freelance, Self-employed, Full-time...: how they work, never a company name
    location: str = ""
    country: str = ""
    profile_url: str = ""
    public_identifier: str = ""
    about: str = ""
    experience: list[str] = field(default_factory=list)
    education: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    honors: list[str] = field(default_factory=list)
    volunteering: list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    projects: list[str] = field(default_factory=list)
    followers: str = ""
    connections: str = ""
    company_linkedin_url: str = ""
    company_website: str = ""
    profile_picture_url: str = ""
    raw: dict | None = None
    full: dict | None = None  # every section as the Actor returned it, for display only; the AI text never reads it

    def as_document(self) -> dict:
        """What is stored on the lead. Empty fields stay empty; nothing is invented."""
        out = {k: v for k, v in self.__dict__.items() if k != "raw"}
        out["raw"] = self.raw
        return out

    def place(self) -> str:
        """Location and country without saying the same thing twice."""
        if self.country and self.country.lower() not in self.location.lower():
            return ", ".join(x for x in (self.location, self.country) if x)
        return self.location

    def to_text(self) -> str:
        """Plain text for the AI, labelled so it knows where it came from. Skips the picture link and empty fields."""
        lines = ["Details from LinkedIn (read automatically; no profile text was pasted):"]
        name = self.full_name or " ".join(x for x in (self.first_name, self.last_name) if x)
        role = " at ".join(x for x in (self.job_title, self.company_name) if x)
        lines.append(", ".join(x for x in (name, role) if x))
        if self.employment:
            lines.append(f"Employment type: {self.employment} (this is how they work, not a company name)")
        if self.headline:
            lines.append(f"Headline: {self.headline}")
        place = self.place()
        if place:
            lines.append(f"Location: {place}")
        if self.about:
            lines.append(f"About: {self.about}")
        counts = ", ".join(x for x in (self.followers and f"{self.followers} followers", self.connections and f"{self.connections} connections") if x)
        if counts:
            lines.append(f"Audience: {counts}")
        for label, items, n in (
            ("Experience", self.experience, 15), ("Education", self.education, 8), ("Skills", self.skills, 25), ("Certifications", self.certifications, 8),
            ("Languages", self.languages, 8), ("Honors and awards", self.honors, 6), ("Volunteering", self.volunteering, 6),
            ("Organizations", self.organizations, 6), ("Projects", self.projects, 6),
        ):
            if items:
                lines.append(f"{label}: " + "; ".join(items[:n]))
        if self.company_linkedin_url:
            lines.append(f"Company LinkedIn: {self.company_linkedin_url}")
        return "\n".join(x for x in lines if x.strip())[:6500]  # the analysis prompt reads the first 7000 characters

    def sections(self) -> str:
        """Which parts were found, with counts: for the owner's diagnostic line. No values."""
        parts = [("headline", bool(self.headline)), ("location", bool(self.location)), ("about", bool(self.about)), ("followers", bool(self.followers))]
        out = [k for k, ok in parts if ok]
        for k in ("experience", "education", "skills", "certifications", "languages", "honors", "volunteering", "organizations", "projects"):
            n = len(getattr(self, k))
            out.append(f"{k} {n}" if n else f"{k} none")
        return ", ".join(out)


def valid_profile_url(url: str) -> str:
    """Canonical https://www.linkedin.com/in/<id> or '' when it is not a profile link."""
    m = PROFILE_URL_RE.match((url or "").strip())
    return f"https://www.linkedin.com/in/{m.group(2)}" if m else ""


# ---------- configuration ----------


def _actor_path(env: Settings) -> str:
    actor = (env.apify_actor_id or "curious_coder/linkedin-profile-scraper").strip().strip("/")
    return actor.replace("/", "~")


def _build_input(env: Settings, url: str) -> dict:
    """Only the profile link. No cookies, no session credentials, no user agent: this app never sends LinkedIn login material."""
    key = (env.apify_input_key or "profileUrls").strip() or "profileUrls"
    # The "urls" field of the supreme_coder Actor takes request objects ({"url": link}); plain strings are rejected as invalid URLs.
    return {key: [{"url": url}] if key == "urls" else [url]}


# ---------- HTTP ----------


def _client(env: Settings) -> httpx.Client:
    return httpx.Client(
        base_url=API,
        headers={"Authorization": f"Bearer {env.apify_api_token.strip()}", "Content-Type": "application/json"},
        timeout=30,
        transport=_transport,
    )


def _check(resp: httpx.Response) -> None:
    code = resp.status_code
    if code < 400:
        return
    if code == 401:
        raise ApifyError("Apify rejected the API token. The owner must check APIFY_API_TOKEN.")
    if code == 402:
        raise ApifyError("The Apify account is out of credit, or the Actor needs a paid plan. Paste the profile text instead.")
    if code == 403:
        raise ApifyError("Apify refused access to this Actor. The owner must check the token's permissions and APIFY_ACTOR_ID.")
    if code == 404:
        raise ApifyError("Apify could not find the Actor. The owner must check APIFY_ACTOR_ID.")
    if code == 429:
        raise ApifyError("Apify rate limit reached. Try again in a few minutes.")
    if code == 400:
        detail, said = "", ""
        try:
            body = resp.json()
            detail = json.dumps(body).lower()
            err = body.get("error") if isinstance(body, dict) else None
            # Only Apify's input-validation reason, which names the field it did not like. Any other error text is not echoed.
            said = str(err.get("message", "")) if isinstance(err, dict) and err.get("type") == "invalid-input" else ""
        except ValueError:
            pass
        if "cookie" in detail:
            raise ApifyError(
                "This Apify Actor needs a logged-in LinkedIn session (cookies), which this app does not provide. "
                "Set APIFY_ACTOR_ID to an Actor that works from a profile link alone, or paste the profile text instead."
            )
        # Apify's own words say which input field it did not like. They are about the request, never about a key.
        said = re.sub(r"apify_api_\w+", "[hidden]", " ".join(said.split())[:300])
        raise ApifyError(
            "Apify rejected the request for this profile. Check APIFY_ACTOR_ID and APIFY_INPUT_KEY "
            "(the Actor's input field for profile links)." + (f" Apify said: {said}" if said else "")
        )
    raise ApifyError(f"Apify returned an error ({code}). Try again later.")


def _run_once(env: Settings, link: str) -> tuple[str, str, list]:
    """One Actor run for one link. Returns (run id, final status, dataset items). Raises ApifyError for anything but an empty or odd result."""
    payload = _build_input(env, link)
    limit = max(30, int(env.apify_timeout_seconds))
    try:
        with _client(env) as c:
            resp = c.post(f"/acts/{_actor_path(env)}/runs", params={"timeout": limit}, json=payload)
            _check(resp)
            run = (resp.json() or {}).get("data") or {}
            run_id, dataset_id = run.get("id"), run.get("defaultDatasetId")
            if not run_id or not dataset_id:
                raise ApifyError("Apify did not start the run. Try again later.")

            deadline = _clock() + limit + 20
            status = run.get("status", "READY")
            while status in ("READY", "RUNNING", "TIMING-OUT", "ABORTING"):
                if _clock() > deadline:
                    try:
                        c.post(f"/actor-runs/{run_id}/abort")
                    except httpx.HTTPError:
                        pass
                    raise ApifyError("LinkedIn reading took too long and was stopped. Try again, or paste the profile text.")
                _sleep(POLL_SECONDS)
                r = c.get(f"/actor-runs/{run_id}")
                _check(r)
                run = (r.json() or {}).get("data") or {}
                status = run.get("status", status)
                dataset_id = run.get("defaultDatasetId") or dataset_id  # always this run's own dataset

            if status == "TIMED-OUT":
                raise ApifyError("LinkedIn reading took too long. Try again, or paste the profile text.")
            if status != "SUCCEEDED":
                raise ApifyError(f"LinkedIn reading failed (Apify run {run_id} ended as {status}). The profile may be private. Paste the profile text instead.")

            # No clean=true: it drops hidden "#" fields and then any item left empty, so an Actor's own error row (for example
            # {"#error": true, "#debug": ...}) would vanish and look like "no data". A few items, because the first may be a stub.
            r = c.get(f"/datasets/{dataset_id}/items", params={"format": "json", "limit": 10})
            _check(r)
            items = r.json()
    except httpx.HTTPError as e:
        raise ApifyError("Could not reach Apify. Check the connection and try again.") from e
    except ValueError as e:
        raise ApifyError("Apify sent a reply that could not be read. Try again later.") from e
    return str(run_id), str(status), items if isinstance(items, list) else []


def _has_content(row: Any) -> bool:
    """A usable row has at least one visible (non-#) field with a value."""
    return isinstance(row, dict) and any(not str(k).startswith("#") and v not in (None, "", [], {}) for k, v in row.items())


def fetch_profile(env: Settings, linkedin_url: str, diag: list[str] | None = None) -> ProfileData:
    """Run the Actor for one profile and return what it found. Raises ApifyError with a user-safe message.

    When the run succeeds but returns nothing, it is tried again with the link as the user typed it and with a trailing slash
    before giving up. `diag`, when given, receives one line per run: run id, status, item count and the first item's field names
    (names only, never values). The caller decides who may see it."""
    url = valid_profile_url(linkedin_url)
    if not url:
        raise ApifyError("That does not look like a LinkedIn profile link (linkedin.com/in/name).")
    if not configured(env):
        raise ApifyError("LinkedIn reading is not turned on. The owner must set APIFY_API_TOKEN.")

    typed = (linkedin_url or "").strip()
    links: list[str] = []
    for cand in (url, typed, url + "/"):
        if cand and cand not in links:
            links.append(cand)

    run_ids: list[str] = []
    row = None
    for link in links:
        run_id, status, items = _run_once(env, link)
        run_ids.append(run_id)
        first = next((i for i in items if isinstance(i, dict)), None)
        if diag is not None:
            fields = ", ".join(sorted(str(k) for k in first)[:40]) if first else "none"
            diag.append(f"Apify run {run_id}: status {status}, {len(items)} item(s), first item fields: {fields}")
        if _has_content(first):
            row = first
            break
    if row is None:
        raise ApifyError(f"The scraper returned no result for this profile (Apify run {', '.join(run_ids)}). It may be private, or the scraper may have failed on it. Paste the profile text instead.")

    status = str(row.get("status") or "").lower()
    if status == "not_found":
        raise ApifyError("That profile is private, deleted, or not in the scraper's data. Paste the profile text instead.")
    if status == "error":
        kind = str(row.get("error_kind") or "")
        if kind == "free_tier_limit":
            raise ApifyError("The scraper's free monthly limit is used up. Upgrade the Apify plan, or paste the profile text instead.")
        if kind == "temporarily_unavailable":
            raise ApifyError("The scraper is temporarily unavailable. Try again later, or paste the profile text instead.")
        raise ApifyError("The scraper could not read that profile. Check the link, or paste the profile text instead.")
    return normalize(row.get("profile") if isinstance(row.get("profile"), dict) else row, url)


# ---------- normalizing ----------


_EMPLOYMENT = {"freelance": "Freelance", "freelancer": "Freelance", "self-employed": "Self-employed", "self employed": "Self-employed", "selfemployed": "Self-employed",
               "full-time": "Full-time", "full time": "Full-time", "part-time": "Part-time", "part time": "Part-time", "contract": "Contract", "contractor": "Contract"}


def employment_word(text: str) -> str:
    """"Freelancer", "Self-employed", "Full-time"... -> the label, or "" if the text is anything else (a real company name)."""
    return _EMPLOYMENT.get(re.sub(r"[^\w -]", "", str(text or "")).strip().lower(), "")


def split_company(raw: str) -> tuple[str, str]:
    """LinkedIn shows "Acme · Full-time" or just "Freelance" where a company name goes. Returns (company, employment type):
    employment words are never a company, so "Freelance" gives ("", "Freelance")."""
    company, kind = [], ""
    for part in re.split(r"\s+[·•|]\s+", str(raw or "")):
        part = part.strip()
        if not part:
            continue
        label = employment_word(part)
        if label:
            kind = kind or label
        else:
            company.append(part)
    return " · ".join(company), kind


def _first(d: dict, *keys: str) -> Any:
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def _s(v: Any) -> str:
    if v is None or isinstance(v, (dict, list)):
        return ""
    return " ".join(str(v).split())[:2000]


def _span(item: dict) -> str:
    period = item.get("timePeriod") if isinstance(item.get("timePeriod"), dict) else {}
    start = _first(item, "startDate", "start", "from", "startYear") or period.get("startDate")
    end = _first(item, "endDate", "end", "to", "endYear") or period.get("endDate")
    if isinstance(start, dict):
        start = start.get("year") or start.get("text") or ""
    if isinstance(end, dict):
        end = end.get("year") or end.get("text") or ""
    start, end = _s(start), _s(end)
    if start and end:
        return f"{start} to {end}"
    return start and f"{start} to present" or ""


def _lines(v: Any, *name_keys: str, limit: int = 20, desc: int = 0) -> list[str]:
    """Turn a list of strings or dicts into short readable lines. Anything odd is skipped, never guessed."""
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, list):
        return []
    out: list[str] = []
    for item in v:
        if isinstance(item, str):
            line = _s(item)
        elif isinstance(item, dict):
            parts = [_s(_first(item, *name_keys))]
            for extra in ("companyName", "company", "schoolName", "school", "subtitle", "degree", "degreeName", "fieldOfStudy", "issuer", "authority"):
                val = _s(item.get(extra))
                if val and val not in parts:
                    parts.append(val)
            span = _span(item)
            line = ", ".join(p for p in parts if p) + (f" ({span})" if span and parts[0] else "")
            note = _s(_first(item, "description", "summary", "about"))[:desc] if desc else ""
            if note and line:
                line += f": {note}"
        else:
            line = ""
        if line and line not in out:
            out.append(line)
        if len(out) >= limit:
            break
    return out


def _reshape(item: dict) -> dict:
    """Flatten the nested shape some Actors use (location{}, position_groups[], educations[]) into what the mapper reads."""
    item = dict(item)
    loc = item.get("location")
    if isinstance(loc, dict):
        item["location"] = _s(_first(loc, "short", "default")) or ", ".join(x for x in (_s(loc.get("city")), _s(loc.get("state"))) if x)
        item.setdefault("country", _s(loc.get("country")))
    groups = item.get("position_groups")
    if isinstance(groups, list) and not item.get("experience"):
        out = []
        for g in groups:
            if not isinstance(g, dict):
                continue
            co = g.get("company") if isinstance(g.get("company"), dict) else {}
            when = g.get("date") if isinstance(g.get("date"), dict) else {}
            for p in g.get("profile_positions") or [{}]:
                p = p if isinstance(p, dict) else {}
                span = p.get("date") if isinstance(p.get("date"), dict) else when
                out.append({"title": p.get("title") or "", "companyName": co.get("name") or "", "startDate": span.get("start") or "", "endDate": span.get("end") or ""})
        item["experience"] = out
    edu = item.get("educations")
    if isinstance(edu, list):
        fixed = []
        for e in edu:
            if isinstance(e, dict) and (isinstance(e.get("school"), dict) or "degree_name" in e or "field_of_study" in e):
                school = e["school"].get("name") if isinstance(e.get("school"), dict) else e.get("school")
                fixed.append({"schoolName": school, "degree": e.get("degree_name") or e.get("degree"), "fieldOfStudy": e.get("field_of_study")})
            else:
                fixed.append(e)  # already flat: leave it alone
        item["educations"] = fixed
    return item


def _safe(v: Any, depth: int = 0) -> Any:
    """Make Actor output safe to store in MongoDB: text keys without dots or a leading $, no integers beyond 8 bytes, no odd types."""
    if depth > 8:
        return None
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            key = str(k).replace(".", "_")
            out[("_" + key) if key.startswith("$") else key] = _safe(x, depth + 1)
        return out
    if isinstance(v, (list, tuple)):
        return [_safe(x, depth + 1) for x in v][:200]
    if isinstance(v, bool) or v is None or isinstance(v, (float, str)):
        return v
    if isinstance(v, int):
        return v if abs(v) < 2**53 else str(v)
    return str(v)


# ---- Full-detail copy, for display only. The analysis text (to_text) never reads it. ---------------------------------------
# Built from the Actor's own field names, with no character or record limits, original line breaks, nothing deduplicated and
# nothing invented. Missing or odd values give empty text or an empty list, never an error.

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_OTHER_SECTIONS = (
    ("languages", "Languages"), ("courses", "Courses"), ("honors", "Honors and awards"), ("projects", "Projects"),
    ("publications", "Publications"), ("patents", "Patents"), ("testScores", "Test scores"), ("organizations", "Organizations"),
    ("volunteerExperiences", "Volunteer experience"), ("volunteerCauses", "Volunteer causes"), ("mutualConnections", "Mutual connections"),
)
_SKIP_KEY_WORDS = ("logo", "image", "picture", "photo", "urn", "trackingid", "versiontag")


def _t(v: Any) -> str:
    """Text exactly as given (line breaks kept, only outer blanks trimmed). Numbers as text; anything else is empty."""
    if isinstance(v, bool) or v is None:
        return ""
    if isinstance(v, (int, float)):
        return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
    if isinstance(v, str):
        return v.replace("\r\n", "\n").replace("\r", "\n").strip()
    return ""


def _d(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _l(v: Any) -> list:
    return v if isinstance(v, list) else []


def _when(v: Any) -> str:
    """{"month": 6, "year": 2016} -> "Jun 2016"; {"year": 2014} -> "2014"; nothing -> ""."""
    v = _d(v)
    year, month = _t(v.get("year")), v.get("month")
    if not year:
        return ""
    if isinstance(month, int) and not isinstance(month, bool) and 1 <= month <= 12:
        return f"{_MONTHS[month - 1]} {year}"
    return year


def _period(item: dict, open_end: bool) -> tuple[str, str]:
    tp = _d(item.get("timePeriod"))
    start, end = _when(tp.get("startDate")), _when(tp.get("endDate"))
    if start and not end and open_end:
        end = "Present"
    return start, end


def _plain(v: Any, depth: int = 0) -> str:
    """Any value as readable text, for sections whose item shape is not confirmed. Keys are the Actor's own; image keys are skipped."""
    if isinstance(v, dict):
        if depth > 3:
            return ""
        lines = []
        for k, x in v.items():
            if any(w in str(k).lower() for w in _SKIP_KEY_WORDS):
                continue
            text = _plain(x, depth + 1)
            if text:
                lines.append(f"{k}: {text}" if "\n" not in text else f"{k}:\n{text}")
        return "\n".join(lines)
    if isinstance(v, list):
        return ", ".join(t for t in (_plain(x, depth + 1) for x in v) if t)
    return _t(v)


def build_full_profile(item: Any) -> dict | None:
    """Every section of one Actor row, for the lead drawer. Returns None if the row is not a dict or something breaks."""
    try:
        if not isinstance(item, dict):
            return None
        company = _d(item.get("currentCompany"))
        created = item.get("created")
        made = ""
        if isinstance(created, (int, float)) and not isinstance(created, bool) and created > 0:
            try:
                made = datetime.fromtimestamp(created / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            except (OverflowError, OSError, ValueError):
                made = ""
        positions = []
        for p in _l(item.get("positions")):
            p = _d(p)
            co = _d(p.get("company"))
            start, end = _period(p, True)
            positions.append({
                "title": _t(p.get("title")), "company": _t(co.get("name")), "company_url": _t(co.get("url")),
                "location": _t(p.get("locationName")), "start": start, "end": end, "duration": _t(p.get("totalDuration")),
                "description": _t(p.get("description")), "insights": _t(p.get("insights")),
            })
        educations = []
        for e in _l(item.get("educations")):
            e = _d(e)
            start, end = _period(e, False)
            educations.append({
                "school": _t(e.get("schoolName")), "school_url": _t(e.get("schoolUrl")), "degree": _t(e.get("degreeName")),
                "field": _t(e.get("fieldOfStudy")), "start": start, "end": end,
            })
        skills = []
        for sk in _l(item.get("skills")):
            sk = _d(sk)
            n = sk.get("endorsements")
            skills.append({"name": _t(sk.get("name")), "endorsements": n if isinstance(n, int) and not isinstance(n, bool) else None})
        certs = []
        for c in _l(item.get("certifications")):
            c = _d(c)
            start, end = _period(c, False)
            certs.append({"name": _t(c.get("name")), "issuer": _t(c.get("issuer")), "authority": _t(c.get("authority")), "start": start, "end": end})
        other = []
        for key, label in _OTHER_SECTIONS:
            lines = [t for t in (_plain(x) for x in _l(item.get(key))) if t]
            if lines:
                other.append({"key": key, "label": label, "items": lines})
        flag = lambda k: item.get(k) if isinstance(item.get(k), bool) else None  # noqa: E731
        return {
            "headline": _t(item.get("headline")), "about": _t(item.get("summary")), "location": _t(item.get("geoLocationName")),
            "country_code": _t(item.get("countryCode")), "followers": _t(item.get("followerCount")), "connections": _t(item.get("connectionsCount")),
            "verified": flag("isVerified"), "premium": flag("premium"), "creator": flag("creator"), "influencer": flag("influencer"),
            "profile_created": made,
            "current_company": {"name": _t(company.get("name")), "url": _t(company.get("url")), "public_id": _t(item.get("companyPublicId"))},
            "positions": [x for x in positions if any(x.values())],
            "educations": [x for x in educations if any(x.values())],
            "skills": [x for x in skills if x["name"]],
            "certifications": [x for x in certs if any(x.values())],
            "other": other,
        }
    except Exception:  # never let a display copy break a profile read
        log.exception("Could not build the full profile copy")
        return None


def _is_current(p: dict) -> bool:
    """A position with a start and no end date (the Actor sends timePeriod.endDate as null for a role that is still held)."""
    tp = p.get("timePeriod") if isinstance(p.get("timePeriod"), dict) else {}
    start = tp.get("startDate") or p.get("startDate")
    end = tp.get("endDate") if "endDate" in tp else p.get("endDate")
    return bool(start) and not end


def _headline_role(headline: str, positions: Any, chosen_company: str) -> tuple[str, str] | None:
    """The Actor's jobTitle/companyName can be the newest entry, such as a part-time board seat, while the person's headline names
    the company they run. When the headline names the company of a role they still hold, and not the company chosen so far,
    return that role's (title, company). Nothing else changes: no headline match means the Actor's own choice stays."""
    head = " ".join(str(headline or "").lower().split())
    if not head or not isinstance(positions, list):
        return None
    if chosen_company and chosen_company.lower() in head:
        return None
    for p in positions:  # newest first, as the Actor sends them
        if not isinstance(p, dict) or not _is_current(p):
            continue
        co = p.get("company") if isinstance(p.get("company"), dict) else {}
        name = _s(co.get("name") or p.get("companyName"))
        title = _s(p.get("title"))
        if len(name) >= 3 and title and name.lower() in head:
            return title, name
    return None


def normalize(item: dict, url: str = "") -> ProfileData:
    original = item
    item = _reshape(item)
    positions = _first(item, "experience", "experiences", "positions", "position", "positionHistory", "workExperience")
    current = {}
    if isinstance(positions, list) and positions and isinstance(positions[0], dict):
        current = positions[0]
    elif isinstance(item.get("position"), dict):
        current = item["position"]
    company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
    pic = _first(item, "profilePicture", "picture_url", "profilePictureUrl", "profileImageUrl", "pictureUrl", "photo", "image", "imgUrl", "avatar")
    if isinstance(pic, dict):
        pic = _first(pic, "url", "src")

    first = _s(_first(item, "firstName", "first_name", "givenName"))
    last = _s(_first(item, "lastName", "last_name", "familyName", "surname"))
    full = _s(_first(item, "fullName", "full_name", "name")) or " ".join(x for x in (first, last) if x)
    title = _s(_first(item, "jobTitle", "job_title", "title", "occupation")) or _s(_first(current, "title", "position", "role"))
    company = (
        _s(_first(item, "companyName", "company_name", "currentCompany", "current_company"))
        or _s(company_obj.get("name"))
        or _s(item.get("company"))
        or _s(_first(current, "companyName", "company", "companyname"))
    )
    alt = _headline_role(_s(_first(item, "headline", "tagline", "subtitle")), positions, company)
    if alt:
        title, company = alt
    company, employment = split_company(company)
    employment = employment or employment_word(_s(_first(current, "employmentType", "employment_type", "jobType")))
    data = ProfileData(
        first_name=first,
        last_name=last,
        full_name=full,
        headline=_s(_first(item, "headline", "tagline", "subtitle")),
        job_title=title,
        company_name=company,
        employment=employment,
        location=_s(_first(item, "location", "locationName", "geoLocationName", "addressWithCountry", "city")),
        country=_s(_first(item, "country", "countryName", "geoCountryName", "countryCode")),
        profile_url=valid_profile_url(_s(_first(item, "linkedinUrl", "input_url", "profileUrl", "profile_url", "url", "inputUrl", "linkedin_url"))) or url,
        public_identifier=_s(_first(item, "publicIdentifier", "public_identifier", "identifier", "username", "vanityName")),
        about=_s(_first(item, "about", "summary", "bio", "description")),
        experience=_lines(positions, "title", "position", "role", limit=15, desc=240),
        education=_lines(_first(item, "education", "educations", "schools"), "schoolName", "school", "name", "institution"),
        skills=_lines(_first(item, "skills", "skillsList"), "name", "skill", "title", limit=30),
        certifications=_lines(_first(item, "certifications", "certificates", "licenses"), "name", "title", "certificate"),
        languages=_lines(_first(item, "languages", "languageList"), "name", "language"),
        honors=_lines(_first(item, "honors", "honorsAndAwards", "awards"), "title", "name", limit=8),
        volunteering=_lines(_first(item, "volunteerExperiences", "volunteering", "volunteer"), "role", "title", "companyName", "organization", limit=8),
        organizations=_lines(_first(item, "organizations"), "name", "organizationName", limit=8),
        projects=_lines(_first(item, "projects"), "title", "name", limit=8),
        followers=_s(_first(item, "followerCount", "followersCount", "followers")),
        connections=_s(_first(item, "connectionsCount", "connectionCount", "connections")),
        company_website=_s(company_obj.get("website") or company_obj.get("domain")),
        company_linkedin_url=_s(_first(item, "companyLinkedinUrl", "companyLinkedInUrl", "company_linkedin_url", "companyUrl", "companyLink")) or _s(company_obj.get("url") or company_obj.get("linkedinUrl")),
        profile_picture_url=_s(pic),
    )
    if not data.public_identifier and data.profile_url:
        m = PROFILE_URL_RE.match(data.profile_url)
        data.public_identifier = m.group(2) if m else ""
    if len(json.dumps(item, default=str)) <= MAX_RAW_BYTES:
        data.raw = _safe(item)
    data.full = build_full_profile(original)  # built from the Actor's row whatever its size, so nothing is lost when raw is too big to keep
    # A reply with nothing useful (for example an error item) must not become a blank lead.
    if not (data.full_name or data.headline or data.job_title or data.company_name or data.about):
        msg = _s(_first(item, "error", "message", "errorMessage"))
        raise ApifyError("LinkedIn returned no readable details for that profile" + (" (the scraper said it could not read it)" if msg else "") + ". Paste the profile text instead.")
    return data
