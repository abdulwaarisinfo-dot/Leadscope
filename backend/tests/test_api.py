import io
from datetime import timedelta

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models import KV, Lead, utcnow
from app.services import apollo, website
from app.services.llm import LLMError

from .conftest import PROFILE_TEXT


def add_lead(client, **extra):
    r = client.post("/api/leads", json={"profile_text": PROFILE_TEXT, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_empty_state(client):
    assert client.get("/api/health").json() == {"ok": True}
    assert client.get("/api/leads").json() == []
    assert client.get("/api/queue").json()["counts"]["due"] == 0


def test_paste_lead_is_analyzed_in_demo_mode(client):
    lead = add_lead(client)
    assert lead["analysis_status"] == "done"
    assert lead["analysis"]["demo"] is True
    assert lead["full_name"] == "Sara Khan"
    assert lead["company_name"] == "Brightline Dental"
    assert lead["stage"] == "ready" and lead["next_action"] == "start_outreach"
    assert lead["contact_path"] == "linkedin_only"
    assert lead["drafts"][0]["key"] == "invite"
    assert any(a["kind"] == "analyzed" for a in lead["activities"])


def test_duplicate_linkedin_url_is_rejected(client):
    add_lead(client, linkedin_url="https://www.linkedin.com/in/sara-khan/?trk=abc")
    r = client.post("/api/leads", json={"profile_text": PROFILE_TEXT, "linkedin_url": "linkedin.com/in/Sara-Khan"})
    assert r.status_code == 409


def test_create_needs_some_material(client):
    assert client.post("/api/leads", json={"profile_text": "hi"}).status_code == 422
    assert client.post("/api/leads", json={"profile_text": PROFILE_TEXT, "company_website": "not a url"}).status_code == 422


def test_full_outreach_flow_through_api(client):
    lead = add_lead(client)
    lid = lead["id"]
    r = client.post(f"/api/leads/{lid}/actions", json={"action": "invite_sent"}).json()
    assert r["stage"] == "invite_sent" and r["next_action"] == "check_acceptance"
    r = client.post(f"/api/leads/{lid}/actions", json={"action": "accepted"}).json()
    assert r["next_action"] == "send_message" and r["drafts"][0]["key"] == "message"
    r = client.post(f"/api/leads/{lid}/actions", json={"action": "message_sent"}).json()
    assert r["stage"] == "contacted" and r["next_action"] == "follow_up"
    assert client.post(f"/api/leads/{lid}/actions", json={"action": "accepted"}).status_code == 409
    r = client.post(f"/api/leads/{lid}/actions", json={"action": "replied"}).json()
    assert r["stage"] == "replied" and r["next_action"] is None
    assert client.post(f"/api/leads/{lid}/actions", json={"action": "invite_sent"}).status_code == 409
    assert client.post(f"/api/leads/{lid}/actions", json={"action": "reopen"}).json()["stage"] in ("contacted", "connected")


def test_queue_buckets_respect_local_day(client):
    lid = add_lead(client)["id"]
    client.post(f"/api/leads/{lid}/actions", json={"action": "invite_sent"})
    with SessionLocal() as db:
        lead = db.get(Lead, lid)
        lead.invite_sent_at = utcnow() - timedelta(days=12)  # check was due 5 days ago
        lead.next_action_at = utcnow() - timedelta(days=5)
        db.commit()
    q = client.get("/api/queue?tz=300").json()
    assert q["counts"]["overdue"] == 1 and q["overdue"][0]["id"] == lid
    assert q["overdue"][0]["next_action_label"] == "Check if they accepted"

    other = add_lead(client, linkedin_url="https://www.linkedin.com/in/other")["id"]
    q = client.get("/api/queue?tz=300").json()
    assert other in [x["id"] for x in q["today"]]  # fresh leads are never overdue


def test_patch_and_delete(client):
    lead = add_lead(client)
    r = client.patch(f"/api/leads/{lead['id']}", json={"email": " Sara@Brightline.example "})
    assert r.json()["email"] == "sara@brightline.example"
    assert r.json()["contact_path"] == "email_and_linkedin"
    assert [b["action"] for b in r.json()["buttons"]] == ["email_sent", "invite_sent"]
    edited = lead["analysis"] | {"linkedin_invite_note": "Edited note"}
    r = client.patch(f"/api/leads/{lead['id']}", json={"analysis": edited})
    assert r.json()["analysis"]["linkedin_invite_note"] == "Edited note"
    assert client.delete(f"/api/leads/{lead['id']}").status_code == 204
    assert client.get(f"/api/leads/{lead['id']}").status_code == 404


CSV = """First Name,Last Name,Title,Company,Email,Person Linkedin Url,Website,Industry,City,Country
Ali,Raza,Founder,Zameen Realty,ali@zameen.example,https://linkedin.com/in/ali-raza,zameen.example,Real Estate,Karachi,Pakistan
Ali,Raza,Founder,Zameen Realty,ali@zameen.example,https://linkedin.com/in/ali-raza,zameen.example,Real Estate,Karachi,Pakistan
Nida,Shah,CEO,Shah Clinic,,https://linkedin.com/in/nida-shah,,Healthcare,Lahore,Pakistan
,,,,,,,,,
"""


def test_csv_import_maps_columns_and_skips_duplicates(client):
    files = {"file": ("apollo.csv", io.BytesIO(CSV.encode()), "text/csv")}
    r = client.post("/api/leads/import", files=files, data={"analyze": "true"})
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 2 and r.json()["skipped_duplicates"] == 1
    leads = {x["full_name"]: x for x in client.get("/api/leads").json()}
    assert leads["Ali Raza"]["email"] == "ali@zameen.example"
    assert leads["Ali Raza"]["contact_path"] == "email_and_linkedin"
    assert leads["Nida Shah"]["location"] == "Lahore, Pakistan"
    assert leads["Nida Shah"]["analysis_status"] == "done"


def test_csv_import_without_analysis_then_analyze_pending(client):
    files = {"file": ("x.csv", io.BytesIO(CSV.encode()), "text/csv")}
    client.post("/api/leads/import", files=files, data={"analyze": "false"})
    assert {x["analysis_status"] for x in client.get("/api/leads").json()} == {"none"}
    assert client.post("/api/leads/analyze-pending").json()["started"] == 2
    assert {x["analysis_status"] for x in client.get("/api/leads").json()} == {"done"}


def test_csv_with_no_known_columns_is_rejected(client):
    files = {"file": ("x.csv", io.BytesIO(b"foo,bar\n1,2\n"), "text/csv")}
    assert client.post("/api/leads/import", files=files).status_code == 422


def test_export_neutralizes_spreadsheet_formulas(client):
    add_lead(client, full_name="=HYPERLINK(\"http://evil\")")
    body = client.get("/api/leads/export.csv").text
    assert "'=HYPERLINK" in body and "\n=HYPERLINK" not in body


# ---------- AI path ----------

GOOD = {
    "extracted": {"full_name": "Sara Khan", "job_title": "Head of Operations", "company_name": "Brightline Dental", "company_website": "", "location": "Lahore"},
    "summary": "Runs operations for a four-clinic dental group.",
    "fit_score": 142,
    "fit_label": "strong",
    "why_fit": "Missed calls and no-shows are a stated problem.",
    "pros": ["Stated pain"],
    "cons": ["Group may already use a vendor"],
    "pains": ["Missed calls"],
    "approach": "LinkedIn first.",
    "offer": "A pilot receptionist for one clinic.",
    "linkedin_invite_note": "word " * 100,
    "first_message": {"subject": "Missed calls at Brightline", "body": "Hi Sara..."},
    "follow_ups": [{"angle": "bump", "body": "a"}, {"angle": "value", "body": "b"}, {"angle": "close", "body": "c"}],
    "evidence": [{"claim": "About says cut missed calls", "source": "profile"}, {"claim": "x", "source": "made_up"}],
    "data_gaps": [],
}


def configure_ai(client):
    r = client.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-test-1234"})
    assert r.status_code == 200
    return r.json()


def test_settings_mask_and_encrypt_keys(client):
    s = configure_ai(client)
    assert s["llm_configured"] and s["llm_key_hint"] == "••••1234" and not s["demo_mode"]
    with SessionLocal() as db:
        row = db.get(KV, "openai_api_key")
        assert row.secret and "sk-test" not in row.value
    assert "sk-test" not in client.get("/api/settings").text


def test_real_ai_result_is_validated_and_cleaned(client, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: GOOD)
    lead = add_lead(client)
    a = lead["analysis"]
    assert a["demo"] is False
    assert a["fit_score"] == 100  # clamped
    assert len(a["linkedin_invite_note"]) <= 300
    assert a["evidence"][1]["source"] == "inferred"  # unknown source coerced
    assert "no company website" not in " ".join(a["data_gaps"]).lower() or lead["company_website"] == ""


def test_ai_failure_is_reported_not_hidden(client, monkeypatch):
    configure_ai(client)

    def boom(*a, **k):
        raise LLMError("OpenAI rejected the API key. Check it in Settings.")

    monkeypatch.setattr("app.services.analysis.generate_json", boom)
    lead = add_lead(client)
    assert lead["analysis_status"] == "failed" and "API key" in lead["analysis_error"]
    assert lead["next_action"] is None
    monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: GOOD)
    r = client.post(f"/api/leads/{lead['id']}/analyze").json()
    assert r["analysis_status"] == "done" and r["next_action"] == "start_outreach"


def test_test_llm_endpoint(client, monkeypatch):
    assert client.post("/api/settings/test-llm").status_code == 422
    configure_ai(client)
    monkeypatch.setattr("app.routes.settings.generate_json", lambda *a, **k: {"ok": True})
    assert client.post("/api/settings/test-llm").json()["ok"] is True


def test_changing_cadence_updates_existing_leads(client):
    lid = add_lead(client)["id"]
    client.post(f"/api/leads/{lid}/actions", json={"action": "email_sent"})
    before = client.get(f"/api/leads/{lid}").json()["next_action_at"]
    client.put("/api/settings", json={"followup_gaps": [10, 10]})
    after = client.get(f"/api/leads/{lid}").json()["next_action_at"]
    assert before != after


# ---------- Apollo ----------


class FakeResp:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload

    def json(self):
        return self._p


def test_apollo_enrichment_fills_email_and_ignores_locked_placeholder(client, monkeypatch):
    client.put("/api/settings", json={"apollo_api_key": "ap-key"})
    seen = {}

    def fake_post(url, params=None, headers=None, timeout=None):
        seen.update(params=params, headers=headers)
        return FakeResp(200, {"person": {"email": "sara@brightline.example", "title": "Head of Operations", "organization": {"name": "Brightline Dental", "website_url": "https://brightline.example"}}})

    monkeypatch.setattr(apollo.httpx, "post", fake_post)
    lead = add_lead(client)
    r = client.post(f"/api/leads/{lead['id']}/enrich")
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "sara@brightline.example" and r.json()["enrich_status"] == "found"
    assert seen["headers"]["x-api-key"] == "ap-key" and seen["params"]["first_name"] == "Sara"
    assert seen["params"]["reveal_personal_emails"] == "false"

    monkeypatch.setattr(apollo.httpx, "post", lambda *a, **k: FakeResp(200, {"person": {"email": "email_not_unlocked@x.com"}}))
    other = add_lead(client, linkedin_url="https://linkedin.com/in/other-person")
    r = client.post(f"/api/leads/{other['id']}/enrich").json()
    assert r["email"] == "" and r["enrich_status"] == "not_found"


def test_enrich_errors_are_readable(client, monkeypatch):
    lead = add_lead(client)
    assert "Settings" in client.post(f"/api/leads/{lead['id']}/enrich").json()["detail"]
    client.put("/api/settings", json={"apollo_api_key": "bad"})
    monkeypatch.setattr(apollo.httpx, "post", lambda *a, **k: FakeResp(401, {}))
    assert "rejected" in client.post(f"/api/leads/{lead['id']}/enrich").json()["detail"]


# ---------- Website reader ----------


def test_website_reader_refuses_internal_addresses():
    for url in ("http://127.0.0.1/admin", "http://localhost:8000", "http://169.254.169.254/latest/meta-data"):
        with pytest.raises(website.WebsiteError):
            website.read_company_site(url)


def test_website_reader_extracts_text_and_follows_relevant_links(monkeypatch):
    pages = {
        "https://acme.example/": '<html><title>Acme | Plumbing</title><meta name="description" content="We fix pipes."><nav>MENU</nav><h1>Acme Plumbing</h1><p>Emergency repairs across Lahore.</p><a href="/services">Services</a><a href="/blog">Blog</a><a href="https://other.example/about">x</a></html>',
        "https://acme.example/services": "<html><h2>Services</h2><li>Leak detection</li><script>bad()</script></html>",
    }
    monkeypatch.setattr(website, "fetch_page", lambda u: (u if u.endswith("/") or "services" in u else u + "/", pages[u if u in pages else u + "/"]))
    snap = website.read_company_site("acme.example")
    assert snap.title.startswith("Acme") and snap.description == "We fix pipes."
    assert "Leak detection" in snap.text and "MENU" not in snap.text and "bad()" not in snap.text
    assert len(snap.pages) == 2


# ---------- Business profile ----------


def test_profile_onboarding_demo_and_save(client, monkeypatch):
    assert client.get("/api/profile").json()["onboarded"] is False
    assert client.post("/api/profile/analyze", json={}).status_code == 422
    r = client.post("/api/profile/analyze", json={"description": "We build AI receptionists for clinics."})
    assert r.status_code == 200 and r.json()["demo"] is True
    body = r.json()["profile"] | {"business_name": "Flintel", "onboarded": True, "icp": {"roles": ["Owner"], "industries": ["Healthcare"]}}
    saved = client.put("/api/profile", json=body).json()
    assert saved["business_name"] == "Flintel" and saved["icp"]["roles"] == ["Owner"] and saved["onboarded"] is True


# ---------- Auth ----------


def test_auth_gate(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "app_password", "s3cret")
    assert client.get("/api/auth/status").json() == {"required": True, "authenticated": False}
    assert client.get("/api/leads").status_code == 401
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "s3cret"}).status_code == 200
    assert client.get("/api/leads").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/leads").status_code == 401


def test_url_only_lead_is_filled_from_apollo(client, monkeypatch):
    client.put("/api/settings", json={"apollo_api_key": "ap-key"})
    person = {"person": {"name": "Ahmed Muazu", "title": "CTO", "city": "Lahore", "country": "Pakistan",
                         "organization": {"name": "Makinzil", "website_url": "https://makinzil.example", "industry": "pharma", "short_description": "Makes medicines."}}}
    monkeypatch.setattr(apollo.httpx, "post", lambda *a, **k: FakeResp(200, person))
    r = client.post("/api/leads", json={"linkedin_url": "https://linkedin.com/in/ahmed-muazu", "enrich": True})
    assert r.status_code == 201, r.text
    lead = client.get(f"/api/leads/{r.json()['id']}").json()
    assert lead["analysis_status"] == "done"
    assert (lead["full_name"], lead["job_title"], lead["company_name"]) == ("Ahmed Muazu", "CTO", "Makinzil")
    assert lead["enrich_status"] == "not_found"  # matched the person, but no email came back


def test_url_only_lead_fails_clearly_when_apollo_has_no_match(client, monkeypatch):
    client.put("/api/settings", json={"apollo_api_key": "ap-key"})
    monkeypatch.setattr(apollo.httpx, "post", lambda *a, **k: FakeResp(200, {"person": None}))
    r = client.post("/api/leads", json={"linkedin_url": "https://linkedin.com/in/nobody-here", "enrich": True})
    lead = client.get(f"/api/leads/{r.json()['id']}").json()
    assert lead["analysis_status"] == "failed" and "Paste" in lead["analysis_error"]


def test_url_only_lead_without_apollo_explains_what_to_do(client):
    r = client.post("/api/leads", json={"linkedin_url": "https://linkedin.com/in/someone-else"})
    lead = client.get(f"/api/leads/{r.json()['id']}").json()
    assert lead["analysis_status"] == "failed" and "Apollo key" in lead["analysis_error"]
