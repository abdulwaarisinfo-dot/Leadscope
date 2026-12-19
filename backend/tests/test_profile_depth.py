"""A real, full LinkedIn profile (Leonardo Meza M., as pasted from the page) in the shape of the Actor's documented output fields.
The inner key names of positions/educations/etc. are the best guess; only the top-level names are from the Apify console."""

from app.services import apify

from .conftest import make_client
from .test_api import GOOD
from .test_apify import FakeApify, add, env, serve  # noqa: F401  (env is a fixture)

URL_L = "https://www.linkedin.com/in/leonardo-meza-m-168342100"

LEO = {
    "firstName": "Leonardo", "lastName": "Meza M.", "headline": "Co-Founder & CTO, BlueCorgi", "jobTitle": "Co-Founder & CTO", "companyName": "BlueCorgi",
    "geoLocationName": "San Francisco, California, United States", "geoCountryName": "United States", "countryCode": "US", "followerCount": 1785, "connectionsCount": 500,
    "inputUrl": URL_L, "publicIdentifier": "leonardo-meza-m-168342100",
    "summary": "Building BlueCorgi, the largest hub for productivity digital tools.",
    "positions": [
        {"title": "Co-Founder & CTO", "companyName": "BlueCorgi", "description": "Co-founder & CTO at BlueCorgi. Building a space that brings together traditional and AI-powered productivity tools for consumers and enterprises.", "timePeriod": {"startDate": {"year": 2024, "month": 3}}},
        {"title": "Software Engineer - AI Consultant", "companyName": "Scale AI", "description": "Enhancing LLMs responses for Software Engineering processes.", "timePeriod": {"startDate": {"year": 2024}, "endDate": {"year": 2025}}},
        {"title": "Peer Director | Student Leadership", "companyName": "San Francisco State University"},
        {"title": "Front Desk Assistant", "companyName": "San Francisco State University"},
        {"title": "Founder | Manager", "companyName": "Taiwan Bubbles", "timePeriod": {"startDate": {"year": 2020}, "endDate": {"year": 2023}}},
        {"title": "Head Chef", "companyName": "Teotihuacan Mexican Restaurant"},
    ],
    "educations": [
        {"schoolName": "San Francisco State University", "degreeName": "Computer Science Undergraduate", "timePeriod": {"startDate": {"year": 2022}, "endDate": {"year": 2025}}},
        {"schoolName": "Feng Chia University", "degreeName": "Computer Science Undergraduate", "timePeriod": {"startDate": {"year": 2020}, "endDate": {"year": 2025}}},
    ],
    "skills": [{"name": "TypeScript"}, {"name": "Business Strategy"}, "JavaScript", "C++"],
    "certifications": [{"name": "AWS Knowledge: Serverless", "authority": "Amazon Web Services (AWS)"}, {"name": "AWS Knowledge: Cloud Essentials", "authority": "Amazon Web Services (AWS)"}],
    "languages": [{"name": "Chinese", "proficiency": "PROFESSIONAL_WORKING"}, {"name": "English", "proficiency": "NATIVE_OR_BILINGUAL"}],
    "honors": [{"title": "Dean's List Fall 2023", "issuer": "San Francisco State University"}],
    "volunteerExperiences": [{"role": "Founding President", "companyName": "Rotaract Club of San Francisco", "cause": "Science and Technology"}],
    "organizations": [{"name": "Society of Hispanic Professional Engineers (SHPE)"}, {"name": "Rotaract SF State Club"}],
    "projects": [],
}


def test_every_section_of_a_full_profile_reaches_the_text_for_the_ai(env):
    d = apify.normalize(LEO, URL_L)
    t = d.to_text()
    for must in ("Leonardo Meza M.", "Co-Founder & CTO at BlueCorgi", "San Francisco, California, United States", "1785 followers", "500 connections",
                 "Building BlueCorgi, the largest hub", "Scale AI", "Taiwan Bubbles", "Teotihuacan Mexican Restaurant", "Head Chef", "Feng Chia University",
                 "San Francisco State University", "TypeScript", "AWS Knowledge: Serverless", "Chinese", "English", "Dean's List Fall 2023",
                 "Founding President", "Society of Hispanic Professional Engineers", "Enhancing LLMs responses"):
        assert must in t, must
    assert "Projects" not in t  # empty sections are left out, never filled in
    assert len(t) < 6500
    s = d.sections()
    assert "experience 6" in s and "education 2" in s and "projects none" in s and "location" in s


def test_the_lead_gets_location_and_the_full_text_and_the_owner_sees_the_counts(client, env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[LEO]))
    seen = {}

    def fake(cfg, system, user):
        seen["user"] = user
        return GOOD

    monkeypatch.setattr("app.services.analysis.generate_json", fake)
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    client.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-own"})
    lead = add(client, linkedin_url=URL_L)
    assert lead["location"].startswith("San Francisco") and lead["job_title"] == "Co-Founder & CTO"
    assert "Location: San Francisco, California, United States" in seen["user"]
    assert "Taiwan Bubbles" in seen["user"] and "Feng Chia University" in seen["user"] and "1785 followers" in seen["user"]
    diag = [a["note"] for a in lead["activities"] if a["kind"] == "profile_fetch_diag"]
    assert any(n.startswith("Read into the analysis (") and "experience 6" in n and "skills 4" in n for n in diag)
    assert any("first item fields:" in n and "positions" in n and "educations" in n for n in diag)
    other = make_client("someone@example.com")
    serve(monkeypatch, FakeApify(items=[LEO]))
    l2 = add(other, linkedin_url=URL_L)
    assert not any(a["kind"] == "profile_fetch_diag" for a in l2["activities"])


def test_a_sparse_actor_item_stays_sparse_and_the_owner_can_see_that_in_the_counts(client, env, monkeypatch):
    sparse = {"firstName": "Leonardo", "lastName": "Meza M.", "jobTitle": "Co-Founder & CTO", "companyName": "BlueCorgi", "summary": "Building BlueCorgi."}
    serve(monkeypatch, FakeApify(items=[sparse]))
    lead = add(client, linkedin_url=URL_L)
    diag = " | ".join(a["note"] for a in lead["activities"] if a["kind"] == "profile_fetch_diag")
    assert "experience none" in diag and "education none" in diag and "location" not in diag.split("Read into the analysis")[1].split(":")[1].split("experience")[0]
    assert lead["location"] == ""  # nothing invented


def test_peer_needs_real_evidence_in_the_prospects_own_words(client, monkeypatch):
    from .test_api import SCORECARD, _icp_profile
    _icp_profile(client)
    serve_leo = lambda *a, **k: {**GOOD, "scorecard": SCORECARD, "prospect_type": "peer", "peer_evidence": "we sell custom AI development to clients"}
    monkeypatch.setattr("app.services.analysis.generate_json", serve_leo)
    from .test_api import add_lead
    d = client.get(f"/api/leads/{add_lead(client)['id']}").json()
    assert d["analysis"]["prospect_type"] == "buyer" and d["analysis"]["peer_evidence"] == ""  # that sentence is not in what was read


def test_full_analysis_path_never_crashes_for_owner_or_normal_account_with_valid_or_invalid_peer_quote(client, env, monkeypatch):
    """LinkedIn link -> mocked Apify (full profile) -> mocked AI with a valid or invalid peer_evidence -> scoring, for both account types."""
    from app.config import get_settings
    from .test_api import SCORECARD, _icp_profile
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    monkeypatch.setattr("app.services.analysis.generate_text", lambda *a, **k: "yes")  # the meaning check agrees
    other = make_client("normal@example.com")
    valid = "Building BlueCorgi, the largest hub for productivity digital tools"  # really in the profile text
    invalid = "we sell custom AI development to clients"  # not in it
    for who, c in (("owner", client), ("normal", other)):
        _icp_profile(c)
        for quote, expect in ((valid, "peer"), (invalid, "buyer")):
            serve(monkeypatch, FakeApify(items=[LEO]))
            monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: {**GOOD, "scorecard": SCORECARD, "prospect_type": "peer", "peer_evidence": quote})
            lead = add(c, linkedin_url=f"https://www.linkedin.com/in/leo-{who}-{expect}")  # a different link each time: duplicates are refused
            a = lead["analysis"]
            assert lead["analysis_status"] == "done", (who, quote, lead.get("analysis_error"))
            assert a["prospect_type"] == expect, (who, quote)
            assert (a["fit_score"] == 30) == (expect == "peer"), (who, quote)
            assert any(n.startswith('Their words: "') for n in a["score_notes"]) == (expect == "peer")
            diag = " | ".join(x["note"] for x in lead["activities"] if x["kind"] == "profile_fetch_diag")
            assert (who == "owner") == bool(diag), who
            for secret in ("Scale AI", "BlueCorgi", "Taiwan Bubbles", "Feng Chia", "San Francisco"):  # counts and field names only, no personal text
                assert secret not in diag, (who, secret)
