"""Audit of privacy. Walks every route the app exposes, so a route added later without protection fails here."""

import json

from app.models import Lead
from app.store import Db, get_database

from .conftest import PROFILE_TEXT, make_client

OPEN_PATHS = {"/api/health", "/api/auth/status", "/api/auth/signup", "/api/auth/login", "/api/auth/logout"}

# A valid body for each route that takes one, so a request is judged by its owner check and not rejected for its shape.
BODIES = {
    ("patch", "/api/leads/{lead_id}"): {"notes": "hacked"},
    ("put", "/api/leads/{lead_id}/fit-feedback"): {"verdict": "high", "note": "hacked"},
    ("post", "/api/leads/{lead_id}/actions"): {"action": "replied"},
    ("post", "/api/leads/{lead_id}/coach"): {"message": "hello there", "kind": "client_reply"},
}


def all_routes():
    from app.main import app

    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            yield method, path


def test_every_route_except_signup_and_login_needs_an_account(anon):
    checked = 0
    for method, path in all_routes():
        if path in OPEN_PATHS:
            continue
        url = path.replace("{lead_id}", "1")
        r = anon.request(method.upper(), url, json={})
        assert r.status_code == 401, f"{method.upper()} {path} answered {r.status_code} without an account"
        checked += 1
    assert checked >= 15


def test_every_lead_route_refuses_another_accounts_lead(client):
    owner = client
    lead = owner.post("/api/leads", json={"profile_text": PROFILE_TEXT}).json()
    lid = lead["id"]
    uid = owner.get("/api/auth/me").json()["id"]
    db = Db(get_database(), uid)
    row = db.get_lead(lid)
    db.add_chat(row, "user", "client_reply", "private reply")
    db.commit()
    before = json.dumps(owner.get(f"/api/leads/{lid}").json(), sort_keys=True)

    intruder = make_client("intruder@example.com")
    seen = 0
    for method, path in all_routes():
        if "{lead_id}" not in path:
            continue
        body = BODIES.get((method, path))
        r = intruder.request(method.upper(), path.replace("{lead_id}", str(lid)), json=body)
        assert r.status_code == 404, f"{method.upper()} {path} answered {r.status_code} for someone else's lead"
        assert "private reply" not in r.text and lead["full_name"] not in r.text
        seen += 1
    assert seen >= 9
    assert json.dumps(owner.get(f"/api/leads/{lid}").json(), sort_keys=True) == before  # nothing was changed or deleted
    assert len(owner.get(f"/api/leads/{lid}/coach").json()) == 1


def test_lists_settings_keys_profile_credits_are_per_account(client, monkeypatch):
    owner = client
    owner.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-owner-SECRET9999", "apollo_api_key": "apollo-owner-8888"})
    owner.put("/api/profile", json={"business_name": "Owner Ltd", "what_we_do": "private pitch", "outreach_template": "owner template", "playbook_notes": "owner lesson", "onboarded": True})
    owner.post("/api/leads", json={"profile_text": PROFILE_TEXT})

    other = make_client("other@example.com")
    assert other.get("/api/leads").json() == []
    assert other.get("/api/queue").json()["counts"]["due"] == 0
    assert "Sara" not in other.get("/api/leads/export.csv").text
    p = other.get("/api/profile").json()
    assert p["business_name"] == "" and p["what_we_do"] == "" and p["outreach_template"] == "" and p["playbook_notes"] == "" and p["onboarded"] is False
    s = other.get("/api/settings")
    assert "9999" not in s.text and "8888" not in s.text and "sk-owner" not in s.text
    sj = s.json()
    assert sj["llm_configured"] is False and sj["apollo_configured"] is False
    # Changing their own settings and profile leaves the owner's untouched.
    other.put("/api/settings", json={"llm_provider": "anthropic", "llm_api_key": "sk-ant-other-1111"})
    other.put("/api/profile", json={"business_name": "Other Ltd"})
    assert owner.get("/api/profile").json()["business_name"] == "Owner Ltd"
    so = owner.get("/api/settings").json()
    assert so["llm_provider"] == "openai" and so["llm_key_hint"] == "••••9999"
    # Stored per account in the database too.
    d = get_database()
    ids = {u["email"]: u["_id"] for u in d.users.find()}
    keys = {(r["user_id"], r["key"]) for r in d.settings.find()}
    assert (ids["owner@example.com"], "openai_api_key") in keys and (ids["other@example.com"], "anthropic_api_key") in keys
    assert (ids["other@example.com"], "openai_api_key") not in keys
    assert d.profiles.count_documents({}) == 2 and len({p["user_id"] for p in d.profiles.find()}) == 2


def test_deleting_an_account_removes_only_that_accounts_data(client):
    client.post("/api/leads", json={"profile_text": PROFILE_TEXT})
    other = make_client("gone@example.com")
    other.post("/api/leads", json={"profile_text": PROFILE_TEXT})
    other.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-gone-0000"})
    assert other.request("DELETE", "/api/auth/account", json={"password": "correct-horse-2"}).status_code == 204
    d = get_database()
    assert d.users.count_documents({}) == 1 and d.leads.count_documents({}) == 1 and d.profiles.count_documents({"user_id": {"$ne": 1}}) == 0
    assert len(client.get("/api/leads").json()) == 1


def test_an_old_client_that_still_sends_setup_code_can_sign_up(anon):
    r = anon.post("/api/auth/signup", json={"email": "old@example.com", "password": "longenough1", "setup_code": "anything"})
    assert r.status_code == 200
