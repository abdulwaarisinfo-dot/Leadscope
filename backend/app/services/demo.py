"""Offline fallback used when no AI key is set, so the whole product can be explored without one.

It is deliberately plain and honest: results are template-based, flagged as demo, and never
pretend to be real analysis.
"""

import re
from urllib.parse import urlparse

DEMO_NOTE = "Demo mode: add an AI key in Settings for real analysis."


def _first_lines(text: str) -> list[str]:
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


def guess_identity(lead) -> dict:
    lines = _first_lines(lead.profile_text)
    name = lead.full_name
    if not name and lines and len(lines[0]) <= 60 and not re.search(r"\d|@|http", lines[0]):
        name = lines[0]
    title, company = lead.job_title, lead.company_name
    headline = lines[1] if len(lines) > 1 else ""
    if headline and (not title or not company):
        m = re.match(r"^(.*?)\s+(?:at|@)\s+(.+?)(?:\s*[|·•-].*)?$", headline)
        if m:
            title = title or m.group(1).strip()
            company = company or m.group(2).strip()
        elif not title:
            title = headline[:120]
    return {
        "full_name": name or "",
        "job_title": title or "",
        "company_name": company or "",
        "company_website": lead.company_website or "",
        "location": lead.location or "",
    }


def demo_analysis(profile, lead, site) -> dict:
    ident = guess_identity(lead)
    icp = profile.icp or {}
    roles = [r.lower() for r in icp.get("roles", [])]
    industries = [i.lower() for i in icp.get("industries", [])]
    site_text = (site.text if site else "").lower()
    title_l = ident["job_title"].lower()

    score, why, pros, cons, evidence = 35, [], [], [], []
    if roles and any(r in title_l or title_l in r for r in roles if r and title_l):
        score += 25
        pros.append("Their job title matches a buyer role in your ICP.")
        evidence.append({"claim": f"Title: {ident['job_title']}", "source": "profile"})
    elif roles:
        cons.append("Their title does not clearly match the roles in your ICP.")
    if industries and any(i in site_text for i in industries):
        score += 20
        pros.append("Their website mentions an industry you target.")
        evidence.append({"claim": "Website mentions a target industry", "source": "website"})
    if site and site.text:
        score += 5
        evidence.append({"claim": site.description or site.title or "Company website was readable", "source": "website"})
    else:
        cons.append("No company website was readable, so this is based on the profile alone.")
    score = max(10, min(85, score))
    label = "strong" if score >= 70 else "possible" if score >= 40 else "weak"

    name = ident["full_name"] or "there"
    first = name.split()[0] if ident["full_name"] else "there"
    company = ident["company_name"] or "your company"
    sender = profile.sender_name or "me"
    biz = profile.business_name or "my studio"
    offer = profile.offer_notes or (f"A short call about {profile.services[0]}." if profile.services else "A short intro call.")
    summary = f"{ident['full_name'] or 'This person'} is {ident['job_title'] or 'a contact'} at {company}."
    if site and (site.description or site.title):
        summary += f" Their site describes the company as: {(site.description or site.title)[:180]}"

    domain = urlparse(site.url).hostname if site else ""
    return {
        "extracted": ident,
        "summary": summary,
        "fit_score": score,
        "fit_label": label,
        "why_fit": " ".join(why) or "Demo estimate based on title and website keywords only.",
        "pros": pros or ["Reachable through LinkedIn."],
        "cons": cons,
        "pains": [],
        "approach": "Send a short LinkedIn request first. After they accept, send the first message. Follow up on the schedule in Settings.",
        "offer": offer,
        "linkedin_invite_note": f"Hi {first}, I work with teams like {company} and thought it would be good to connect. - {sender}",
        "first_message": {
            "subject": f"Quick idea for {company}",
            "body": (
                f"Hi {first},\n\nI'm {sender} from {biz}. I came across {company}"
                f"{' (' + domain + ')' if domain else ''} and wanted to share a specific idea: {offer}\n\n"
                "Would it be useful if I sent a few details?\n\nThanks,\n" + sender
            ),
        },
        "follow_ups": [
            {"angle": "Short bump", "body": f"Hi {first}, following up on my note. Happy to send details if useful."},
            {"angle": "Add value", "body": f"Hi {first}, one more thought for {company}: {offer} Worth a quick look?"},
            {"angle": "Graceful close", "body": f"Hi {first}, I'll stop here so I don't clutter your inbox. If timing changes, I'm easy to find."},
        ],
        "evidence": evidence,
        "data_gaps": [DEMO_NOTE] + ([] if site and site.text else ["No company website text was available."]),
        "demo": True,
    }


def demo_business(site, description: str, website_url: str) -> dict:
    host = urlparse(site.url).hostname if site else (urlparse(website_url).hostname or "")
    name = (site.title.split("|")[0].split("-")[0].strip() if site and site.title else "") or (host or "").removeprefix("www.").split(".")[0].title()
    what = (site.description if site and site.description else "") or description
    return {
        "business_name": name,
        "what_we_do": what[:400],
        "services": [],
        "tone": "Direct, warm, short. No hype.",
        "offer_notes": "",
        "icp": {"industries": [], "roles": [], "company_size": "", "regions": [], "pains": [], "disqualifiers": []},
    }
