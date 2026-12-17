"""Apify LinkedIn profile extraction: a LinkedIn profile URL in, normalized profile data out.

Runs the Apify Actor named in APIFY_ACTOR_ID (default curious_coder/linkedin-profile-scraper) through Apify's HTTP API.
The Actor's inputs are cookie, urls, userAgent, proxy (required) plus optional fields we leave at their defaults. The cookie,
user agent and proxy come from the server's environment only. They are never stored in the database, never sent to the browser
and never put in an error message.
"""

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..config import Settings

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
    company_linkedin_url: str = ""
    profile_picture_url: str = ""
    raw: dict | None = None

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
        if self.headline:
            lines.append(f"Headline: {self.headline}")
        place = self.place()
        if place:
            lines.append(f"Location: {place}")
        if self.about:
            lines.append(f"About: {self.about}")
        for label, items in (("Experience", self.experience), ("Education", self.education), ("Skills", self.skills), ("Certifications", self.certifications), ("Languages", self.languages)):
            if items:
                lines.append(f"{label}: " + "; ".join(items[:12]))
        if self.company_linkedin_url:
            lines.append(f"Company LinkedIn: {self.company_linkedin_url}")
        return "\n".join(x for x in lines if x.strip())


def valid_profile_url(url: str) -> str:
    """Canonical https://www.linkedin.com/in/<id> or '' when it is not a profile link."""
    m = PROFILE_URL_RE.match((url or "").strip())
    return f"https://www.linkedin.com/in/{m.group(2)}" if m else ""


# ---------- configuration ----------


def _actor_path(env: Settings) -> str:
    actor = (env.apify_actor_id or "curious_coder/linkedin-profile-scraper").strip().strip("/")
    return actor.replace("/", "~")


def _cookies(env: Settings) -> list:
    raw = (env.apify_linkedin_cookies or "").strip()
    if not raw:
        raise ApifyError(
            "LinkedIn reading is not fully set up on this server. The owner must add APIFY_LINKEDIN_COOKIES "
            "(the Actor needs a logged-in LinkedIn session). Paste the profile text instead."
        )
    try:
        cookies = json.loads(raw)
    except ValueError:
        cookies = None
    if not isinstance(cookies, list) or not cookies:
        raise ApifyError("APIFY_LINKEDIN_COOKIES is not a JSON list of cookies, so LinkedIn could not be read. Paste the profile text instead.")
    return cookies


def _build_input(env: Settings, url: str) -> dict:
    ua = (env.apify_user_agent or "").strip()
    if not ua:
        raise ApifyError("LinkedIn reading is not fully set up on this server. The owner must add APIFY_USER_AGENT. Paste the profile text instead.")
    proxy: dict[str, Any] = {"useApifyProxy": True}
    if (env.apify_proxy_country or "").strip():
        proxy["apifyProxyCountry"] = env.apify_proxy_country.strip().upper()
    return {"cookie": _cookies(env), "urls": [url], "userAgent": ua, "proxy": proxy}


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
        raise ApifyError("Apify rejected the request for this profile. Paste the profile text instead.")
    raise ApifyError(f"Apify returned an error ({code}). Try again later.")


def fetch_profile(env: Settings, linkedin_url: str) -> ProfileData:
    """Run the Actor for one profile and return what it found. Raises ApifyError with a user-safe message."""
    url = valid_profile_url(linkedin_url)
    if not url:
        raise ApifyError("That does not look like a LinkedIn profile link (linkedin.com/in/name).")
    if not configured(env):
        raise ApifyError("LinkedIn reading is not turned on. The owner must set APIFY_API_TOKEN.")
    payload = _build_input(env, url)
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
                dataset_id = run.get("defaultDatasetId") or dataset_id

            if status == "TIMED-OUT":
                raise ApifyError("LinkedIn reading took too long. Try again, or paste the profile text.")
            if status != "SUCCEEDED":
                raise ApifyError("LinkedIn reading failed. The profile may be private, or the LinkedIn session may have expired. Paste the profile text instead.")

            r = c.get(f"/datasets/{dataset_id}/items", params={"clean": "true", "limit": 1, "format": "json"})
            _check(r)
            items = r.json()
    except httpx.HTTPError as e:
        raise ApifyError("Could not reach Apify. Check the connection and try again.") from e
    except ValueError as e:
        raise ApifyError("Apify sent a reply that could not be read. Try again later.") from e

    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        raise ApifyError("LinkedIn returned no data for that profile. It may be private. Paste the profile text instead.")
    return normalize(items[0], url)


# ---------- normalizing ----------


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
    start = _first(item, "startDate", "start", "from", "startYear", "timePeriod")
    end = _first(item, "endDate", "end", "to", "endYear")
    if isinstance(start, dict):
        start = start.get("year") or start.get("text") or ""
    if isinstance(end, dict):
        end = end.get("year") or end.get("text") or ""
    start, end = _s(start), _s(end)
    if start and end:
        return f"{start} to {end}"
    return start and f"{start} to present" or ""


def _lines(v: Any, *name_keys: str, limit: int = 20) -> list[str]:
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
        else:
            line = ""
        if line and line not in out:
            out.append(line)
        if len(out) >= limit:
            break
    return out


def normalize(item: dict, url: str = "") -> ProfileData:
    positions = _first(item, "experience", "experiences", "positions", "position", "positionHistory", "workExperience")
    current = {}
    if isinstance(positions, list) and positions and isinstance(positions[0], dict):
        current = positions[0]
    elif isinstance(item.get("position"), dict):
        current = item["position"]
    company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
    pic = _first(item, "profilePicture", "profilePictureUrl", "profileImageUrl", "pictureUrl", "photo", "image", "imgUrl", "avatar")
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
    data = ProfileData(
        first_name=first,
        last_name=last,
        full_name=full,
        headline=_s(_first(item, "headline", "tagline", "subtitle")),
        job_title=title,
        company_name=company,
        location=_s(_first(item, "location", "locationName", "geoLocationName", "addressWithCountry", "city")),
        country=_s(_first(item, "country", "countryName", "geoCountryName", "countryCode")),
        profile_url=valid_profile_url(_s(_first(item, "linkedinUrl", "profileUrl", "profile_url", "url", "inputUrl", "linkedin_url"))) or url,
        public_identifier=_s(_first(item, "publicIdentifier", "public_identifier", "username", "vanityName")),
        about=_s(_first(item, "about", "summary", "bio", "description")),
        experience=_lines(positions, "title", "position", "role"),
        education=_lines(_first(item, "education", "educations", "schools"), "schoolName", "school", "name", "institution"),
        skills=_lines(_first(item, "skills", "skillsList"), "name", "skill", "title", limit=30),
        certifications=_lines(_first(item, "certifications", "certificates", "licenses"), "name", "title", "certificate"),
        languages=_lines(_first(item, "languages", "languageList"), "name", "language"),
        company_linkedin_url=_s(_first(item, "companyLinkedinUrl", "companyLinkedInUrl", "company_linkedin_url", "companyUrl", "companyLink")) or _s(company_obj.get("url") or company_obj.get("linkedinUrl")),
        profile_picture_url=_s(pic),
    )
    if not data.public_identifier and data.profile_url:
        m = PROFILE_URL_RE.match(data.profile_url)
        data.public_identifier = m.group(2) if m else ""
    if len(json.dumps(item, default=str)) <= MAX_RAW_BYTES:
        data.raw = item
    # A reply with nothing useful (for example an error item) must not become a blank lead.
    if not (data.full_name or data.headline or data.job_title or data.company_name or data.about):
        msg = _s(_first(item, "error", "message", "errorMessage"))
        raise ApifyError("LinkedIn returned no readable details for that profile" + (" (the scraper said it could not read it)" if msg else "") + ". Paste the profile text instead.")
    return data
