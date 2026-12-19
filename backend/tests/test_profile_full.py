"""The full-detail LinkedIn copy: complete for display, never read by the AI text, never written when an old lead is shown."""

import copy
import json
from pathlib import Path

from app.models import Lead
from app.schemas import LinkedInData
from app.services import apify, serialize

from .test_apify import FakeApify, add, env, serve  # noqa: F401  (env is a fixture)

FIX = Path(__file__).parent / "fixtures"
ROW = json.loads((FIX / "profile_row_sample.json").read_text())
URL = "https://www.linkedin.com/in/sample-person-123456"


def row():
    return copy.deepcopy(ROW)


def test_ai_text_is_exactly_what_it_was_before_the_full_copy_existed():
    d = apify.normalize(row(), URL)
    assert d.to_text() == (FIX / "profile_ai_text_baseline.txt").read_text()  # captured from the code before this change
    no_full = apify.normalize(row(), URL)
    no_full.full = None
    assert no_full.to_text() == d.to_text()
    assert len(d.to_text()) <= 6500
    assert "15" in d.sections() and "skills 15" in d.sections()  # the AI-side lists keep their old, deduplicated shape


def test_full_copy_has_every_record_and_the_original_text():
    f = apify.normalize(row(), URL).full
    assert [p["company"] for p in f["positions"]] == ["HRM Solutions Dubai", "HRM Solutions Dubai", "Accor", "Jumeirah Group / Jumeirah Hotels & Resorts", "Oberoi Hotels & Resorts"]
    founder = f["positions"][0]
    assert founder["description"] == ROW["positions"][0]["description"]  # about 1000 characters, no cut, paragraph breaks kept
    assert len(founder["description"]) > 900 and "\n\n" in founder["description"]
    assert founder["start"] == "Jun 2016" and founder["end"] == "Present" and founder["duration"] == "10 yrs 7 mos"
    assert founder["location"] == "UAE I UK I India I KSA · On-site" and founder["company_url"].endswith("/78287246/")
    assert f["positions"][1]["start"] == "2014" and f["positions"][1]["end"] == "2016"
    assert f["about"] == ROW["summary"].strip() and "\n" in f["about"]
    assert [e["school"] for e in f["educations"]] == ["Oberoi School Of Hotel Management", "Oberoi Centre for Learning and Development"]
    assert f["educations"][1]["start"] == "Jun 1991" and f["educations"][1]["end"] == "Apr 1993"
    assert f["certifications"] == [{"name": "Associate Professional in Human Resources (aPHR)", "issuer": "Cornell University", "authority": "Cornell University", "start": "", "end": ""}]
    assert f["current_company"]["name"] == "HRM Solutions Dubai" and f["verified"] is True and f["premium"] is True and f["creator"] is True and f["influencer"] is False
    assert f["followers"] == "87335" and f["connections"] == "30000" and f["profile_created"] == "2021-12-17"


def test_all_thirty_skills_are_kept_including_repeats():
    f = apify.normalize(row(), URL).full
    names = [s["name"] for s in f["skills"]]
    assert len(names) == 30 and len(set(names)) == 15
    assert [s["name"] for s in f["skills"]][:3] == ["Public Speaking", "Business Ownership", "New Business Development"]
    assert f["skills"][0]["endorsements"] == 8 and f["skills"][7]["endorsements"] == 0


def test_empty_sections_stay_empty_and_nothing_is_invented():
    f = apify.normalize(row(), URL).full
    assert f["other"] == []  # languages, courses, honors, projects... were empty arrays
    bare = apify.build_full_profile({"firstName": "A", "headline": "H"})
    assert bare["positions"] == [] and bare["educations"] == [] and bare["skills"] == [] and bare["about"] == "" and bare["followers"] == ""
    assert bare["verified"] is None and bare["profile_created"] == ""


def test_sections_that_do_return_items_are_listed_with_the_actors_own_keys():
    r = row()
    r["languages"] = [{"name": "English", "proficiency": "NATIVE_OR_BILINGUAL"}, "Hindi"]
    r["honors"] = [{"title": "Award", "issuer": "Body", "logo": {"x": "https://img"}}]
    f = apify.normalize(r, URL).full
    sec = {s["key"]: s["items"] for s in f["other"]}
    assert sec["languages"] == ["name: English\nproficiency: NATIVE_OR_BILINGUAL", "Hindi"]
    assert sec["honors"] == ["title: Award\nissuer: Body"]  # image keys are skipped


def test_excluded_fields_never_appear_in_the_full_copy_or_the_api():
    r = row()
    r.update(pictureUrl={"800x800": "https://media.licdn.com/pic.jpg"}, coverImageUrl={"w": "https://media.licdn.com/cover.jpg"}, birthDate={"month": 3, "day": 4}, pronoun="HE_HIM",
             id="955304683", profileId="ACoAAB", trackingId="trk123", versionTag="999", geoUrn="urn:li:fsd_geo:1", pronunciationUrl="https://p", connectionType="OUT_OF_NETWORK",
             availablePremiumFeatures=["X"])
    r["positions"][0]["company"]["logo"] = {"200x200": "https://media.licdn.com/logo.png"}
    d = apify.normalize(r, URL)
    text = json.dumps(d.full)
    for bad in ("licdn", "955304683", "ACoAAB", "trk123", "urn:li", "HE_HIM", "birth", "pronoun", "OUT_OF_NETWORK", "PROFILE_CUSTOM"):
        assert bad not in text
    api = LinkedInData.model_validate(d.as_document()).model_dump_json()
    assert "licdn" not in api and "ACoAAB" not in api and '"raw"' not in api and "picture" not in api


def test_malformed_nested_values_never_raise():
    weird = {"positions": [None, "x", {"company": "Acme", "timePeriod": "bad", "title": 5}, {"title": None, "company": {"name": ["a"]}}], "educations": {"a": 1}, "skills": [None, {"name": None}, {"name": "Go", "endorsements": "many"}],
             "certifications": [3], "currentCompany": [], "created": "soon", "followerCount": [1], "languages": [[1, 2], None, {"a": {"b": {"c": {"d": {"e": 1}}}}}]}
    f = apify.build_full_profile(weird)
    assert f["positions"] == [{"title": "5", "company": "", "company_url": "", "location": "", "start": "", "end": "", "duration": "", "description": "", "insights": ""}]
    assert f["educations"] == [] and f["skills"] == [{"name": "Go", "endorsements": None}] and f["profile_created"] == "" and f["followers"] == ""
    assert apify.build_full_profile("nope") is None and apify.build_full_profile(None) is None


def test_full_copy_is_built_even_when_the_raw_row_is_too_big_to_keep(monkeypatch):
    monkeypatch.setattr(apify, "MAX_RAW_BYTES", 100)
    d = apify.normalize(row(), URL)
    assert d.raw is None and len(d.full["positions"]) == 5 and len(d.full["skills"]) == 30


def test_a_new_read_returns_the_full_copy_through_the_api(client, env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[row()]))
    lead = add(client, linkedin_url=URL)
    pd = client.get(f"/api/leads/{lead['id']}").json()["profile_data"]
    assert len(pd["full"]["positions"]) == 5 and len(pd["full"]["skills"]) == 30
    assert pd["full"]["positions"][0]["description"] == ROW["positions"][0]["description"]
    assert '"raw"' not in json.dumps(pd) and "licdn" not in json.dumps(pd)


def test_an_older_lead_gets_the_full_copy_from_raw_without_any_write():
    d = apify.normalize(row(), URL)
    old = d.as_document()
    old.pop("full")  # a lead saved before this change
    lead = Lead(id=1, user_id="u", profile_data=old)
    before = copy.deepcopy(lead.profile_data)
    out = serialize.lead_detail(lead).profile_data
    assert out.full is not None and len(out.full.positions) == 5 and len(out.full.skills) == 30
    assert lead.profile_data == before and "full" not in lead.profile_data  # nothing written back to the lead


def test_an_older_lead_without_raw_keeps_the_short_display():
    old = apify.normalize(row(), URL).as_document()
    old.pop("full")
    old["raw"] = None
    out = serialize.lead_detail(Lead(id=1, user_id="u", profile_data=old)).profile_data
    assert out.full is None and out.experience  # falls back to the earlier lists


def test_a_pasted_lead_has_no_profile_data_and_no_full(client):
    lead = client.post("/api/leads", json={"profile_text": "Dana Reyes\nFounder at Acme Dental\nManchester, UK"}).json()
    assert lead["profile_data"] is None


# ---- Title and company: the role the headline names beats a newer side role ------------------------------------------------
# Built from what the Bruce K Lee screenshots show (a part-time board seat is the newest entry; his headline names Keebeck).
# Mocked: his real Actor row was not available.

def _role(title, company, start_year, end_year=None):
    return {"title": title, "company": {"name": company}, "timePeriod": {"startDate": {"year": start_year}, "endDate": {"year": end_year} if end_year else None}}


BRUCE = {
    "firstName": "Bruce", "lastName": "Lee", "headline": "Founder and CEO, Keebeck Wealth Management",
    "jobTitle": "Board Advisor", "companyName": "House of Vanderbilt", "geoLocationName": "Chicago, Illinois, United States",
    "positions": [_role("Board Advisor", "House of Vanderbilt", 2026), _role("Founder and CEO, Wealth Advisor", "Keebeck Wealth Management", 2018),
                  _role("Investment Committee Member", "Cognitive Capital Partners", 2019)],
}


def test_headline_company_beats_a_newer_side_role():
    d = apify.normalize(copy.deepcopy(BRUCE), "https://www.linkedin.com/in/bruce")
    assert d.job_title == "Founder and CEO, Wealth Advisor" and d.company_name == "Keebeck Wealth Management"
    assert "Founder and CEO, Wealth Advisor at Keebeck Wealth Management" in d.to_text()
    assert d.full["positions"][0]["company"] == "House of Vanderbilt"  # the display copy still lists every role as returned


def test_no_headline_match_keeps_the_actors_own_choice():
    r = copy.deepcopy(BRUCE)
    r["headline"] = "Helping families keep what they earn"
    d = apify.normalize(r, "https://www.linkedin.com/in/bruce")
    assert (d.job_title, d.company_name) == ("Board Advisor", "House of Vanderbilt")


def test_company_already_in_the_headline_is_left_alone():
    r = copy.deepcopy(BRUCE)
    r["headline"] = "Board Advisor at House of Vanderbilt | Founder of Keebeck Wealth Management"
    d = apify.normalize(r, "https://www.linkedin.com/in/bruce")
    assert (d.job_title, d.company_name) == ("Board Advisor", "House of Vanderbilt")


def test_a_role_that_has_ended_is_not_chosen_from_the_headline():
    r = copy.deepcopy(BRUCE)
    r["positions"][1] = _role("Founder and CEO, Wealth Advisor", "Keebeck Wealth Management", 2018, 2022)
    d = apify.normalize(r, "https://www.linkedin.com/in/bruce")
    assert (d.job_title, d.company_name) == ("Board Advisor", "House of Vanderbilt")


def test_the_sample_profile_is_unaffected():
    d = apify.normalize(row(), URL)
    assert (d.job_title, d.company_name) == ("Founder", "HRM Solutions Dubai")
