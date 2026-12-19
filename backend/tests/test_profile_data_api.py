"""The lead detail API exposes the mapped LinkedIn fields that were saved, and nothing else from the Actor."""

import json

from app.schemas import LinkedInData

from .test_apify import FakeApify, add, env, serve  # noqa: F401  (env is a fixture)
from .test_profile_depth import LEO

URL = "https://www.linkedin.com/in/leonardo-meza-m-168342100"
EXPOSED = {"headline", "about", "location", "country", "followers", "connections", "experience", "education", "skills", "certifications", "languages", "honors", "volunteering", "organizations", "projects", "full"}


def test_detail_has_the_mapped_fields_and_no_raw_or_picture(client, env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[{**LEO, "pictureUrl": "https://media.licdn.com/secret-picture.jpg"}]))
    lead = add(client, linkedin_url=URL)
    pd = client.get(f"/api/leads/{lead['id']}").json()["profile_data"]
    assert set(pd) == EXPOSED  # exactly these keys: no raw, no profile_picture_url, no ids
    assert pd["followers"] == "1785" and pd["location"] and pd["experience"] and pd["education"] and pd["skills"]
    assert any("Scale AI" in x for x in pd["experience"]) and any("Feng Chia" in x for x in pd["education"])
    body = json.dumps(client.get(f"/api/leads/{lead['id']}").json())
    assert "secret-picture" not in body and '"raw"' not in body


def test_list_endpoint_and_older_consumers_are_unchanged(client, env, monkeypatch):
    serve(monkeypatch, FakeApify(items=[LEO]))
    add(client, linkedin_url=URL)
    rows = client.get("/api/leads").json()
    assert rows and "profile_data" not in rows[0] and "profile_text" not in rows[0]  # the list never carried either


def test_a_pasted_lead_has_no_profile_data(client):
    lead = client.post("/api/leads", json={"profile_text": "Dana Reyes\nFounder at Acme Dental\nManchester, UK\nAbout: We run three dental clinics."}).json()
    assert lead["profile_data"] is None


def test_odd_stored_values_never_break_the_response():
    d = LinkedInData.model_validate({"headline": None, "about": 5, "experience": None, "skills": ["a", None, "", 7], "raw": {"x": 1}, "profile_picture_url": "https://x/y.jpg", "company_name": "Acme"})
    assert d.headline == "" and d.about == "5" and d.experience == [] and d.skills == ["a", "7"]
    assert not hasattr(d, "raw") and not hasattr(d, "profile_picture_url") and not hasattr(d, "company_name")
