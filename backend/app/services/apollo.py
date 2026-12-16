"""Apollo people enrichment: look up a work email for someone you already know about."""

from dataclasses import dataclass

import httpx

MATCH_URL = "https://api.apollo.io/api/v1/people/match"


class ApolloError(Exception):
    pass


@dataclass
class ApolloResult:
    email: str = ""
    email_status: str = ""
    phone: str = ""
    title: str = ""
    company: str = ""
    website: str = ""
    linkedin_url: str = ""
    name: str = ""
    headline: str = ""
    location: str = ""
    industry: str = ""
    company_about: str = ""
    company_size: str = ""


def match_person(
    api_key: str,
    *,
    first_name: str = "",
    last_name: str = "",
    domain: str = "",
    organization_name: str = "",
    linkedin_url: str = "",
) -> ApolloResult | None:
    if not api_key:
        raise ApolloError("Add your Apollo API key in Settings first.")
    params = {
        "first_name": first_name,
        "last_name": last_name,
        "domain": domain,
        "organization_name": organization_name,
        "linkedin_url": linkedin_url,
        "reveal_personal_emails": "false",
        "reveal_phone_number": "false",
    }
    params = {k: v for k, v in params.items() if v}
    if not (linkedin_url or (first_name and (domain or organization_name))):
        raise ApolloError("Apollo needs a LinkedIn URL, or a name plus company, to find someone.")
    try:
        resp = httpx.post(
            MATCH_URL,
            params=params,
            headers={"x-api-key": api_key, "Content-Type": "application/json", "Cache-Control": "no-cache"},
            timeout=30,
        )
    except httpx.HTTPError as e:
        raise ApolloError("Could not reach Apollo. Check your connection and try again.") from e
    if resp.status_code in (401, 403):
        raise ApolloError("Apollo rejected the API key. Check it in Settings.")
    if resp.status_code == 429:
        raise ApolloError("Apollo rate limit reached. Try again in a minute.")
    if resp.status_code >= 400:
        raise ApolloError(f"Apollo returned an error ({resp.status_code}).")

    person = (resp.json() or {}).get("person")
    if not person:
        return None
    email = person.get("email") or ""
    if "email_not_unlocked" in email:
        email = ""
    org = person.get("organization") or {}
    phones = person.get("phone_numbers") or []
    phone = (phones[0].get("sanitized_number") or "") if phones and isinstance(phones[0], dict) else ""
    return ApolloResult(
        email=email,
        email_status=person.get("email_status") or "",
        phone=phone,
        title=person.get("title") or "",
        company=org.get("name") or "",
        website=org.get("website_url") or "",
        linkedin_url=person.get("linkedin_url") or "",
        name=person.get("name") or " ".join(x for x in (person.get("first_name"), person.get("last_name")) if x),
        headline=person.get("headline") or "",
        location=", ".join(x for x in (person.get("city"), person.get("state"), person.get("country")) if x),
        industry=org.get("industry") or "",
        company_about=(org.get("short_description") or "")[:600],
        company_size=str(org.get("estimated_num_employees") or ""),
    )
