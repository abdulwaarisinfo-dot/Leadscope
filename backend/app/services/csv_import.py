"""Import leads from a CSV export (Apollo columns are recognized, other tools work too)."""

import csv
import io
import re

MAX_ROWS = 500

ALIASES = {
    "first_name": {"firstname", "first"},
    "last_name": {"lastname", "last"},
    "full_name": {"name", "fullname", "contactname", "personname"},
    "job_title": {"title", "jobtitle", "position", "headline"},
    "company_name": {"company", "companyname", "organization", "organizationname", "accountname"},
    "company_website": {"website", "companywebsite", "companydomain", "domain", "organizationwebsite", "websiteurl"},
    "linkedin_url": {"personlinkedinurl", "linkedinurl", "linkedin", "profileurl", "linkedinprofile", "linkedinprofileurl"},
    "email": {"email", "emailaddress", "workemail", "primaryemail"},
    "phone": {"phone", "mobilephone", "workdirectphone", "directphone", "phonenumber", "corporatephone"},
    "city": {"city", "personcity"},
    "state": {"state", "personstate"},
    "country": {"country", "personcountry"},
    "industry": {"industry"},
    "keywords": {"keywords"},
    "seniority": {"seniority"},
    "description": {"shortdescription", "companydescription", "about", "summary", "description"},
}
_LOOKUP = {alias: field for field, aliases in ALIASES.items() for alias in aliases}


def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def parse_csv(raw: bytes) -> tuple[list[dict], list[str]]:
    """Return (rows, problems). Each row is a dict of lead fields plus a synthesized profile_text."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], ["The file has no header row."]

    mapping = {h: _LOOKUP.get(_norm(h)) for h in reader.fieldnames}
    if not any(mapping.values()):
        return [], ["No recognizable columns. Include at least a name, email or LinkedIn URL column."]

    rows: list[dict] = []
    problems: list[str] = []
    for i, rec in enumerate(reader, start=2):
        if i - 1 > MAX_ROWS:
            problems.append(f"Only the first {MAX_ROWS} rows were imported.")
            break
        data: dict[str, str] = {}
        extras: list[str] = []
        for header, value in rec.items():
            value = (value or "").strip()
            if not value or header is None:
                continue
            fld = mapping.get(header)
            if fld:
                data.setdefault(fld, value)
            else:
                extras.append(f"{header.strip()}: {value}")
        name = data.get("full_name") or " ".join(p for p in (data.get("first_name"), data.get("last_name")) if p)
        if not (name or data.get("linkedin_url") or data.get("email")):
            continue
        location = ", ".join(p for p in (data.get("city"), data.get("state"), data.get("country")) if p)
        lines = [name, f"{data.get('job_title', '')} at {data.get('company_name', '')}".strip(" at")]
        for label, key in (("Seniority", "seniority"), ("Industry", "industry"), ("Keywords", "keywords"), ("Company description", "description")):
            if data.get(key):
                lines.append(f"{label}: {data[key]}")
        if location:
            lines.append(f"Location: {location}")
        lines += extras[:8]
        rows.append(
            {
                "full_name": name,
                "job_title": data.get("job_title", ""),
                "company_name": data.get("company_name", ""),
                "company_website": data.get("company_website", ""),
                "linkedin_url": data.get("linkedin_url", ""),
                "email": data.get("email", ""),
                "phone": data.get("phone", ""),
                "location": location,
                "profile_text": "\n".join(ln for ln in lines if ln),
            }
        )
    return rows, problems
