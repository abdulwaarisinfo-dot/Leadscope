"""Typing suggestions for the onboarding pills."""

from app.config import get_settings
from app.services import analysis

from .conftest import make_client


def own_key(client):
    r = client.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-test-1234"})
    assert r.status_code == 200, r.text


def test_no_ai_means_no_typing_suggestions_and_no_error(client):
    r = client.post("/api/profile/suggest", json={"field": "services", "query": "den"})
    assert r.status_code == 200 and r.json() == {"items": [], "ai": False}


def test_ai_suggestions_are_cleaned_and_exclude_what_is_chosen_or_typed(client, monkeypatch):
    own_key(client)
    seen = {}

    def fake(cfg, system, user):
        seen["user"] = user
        return {"items": ["Dental Marketing", "dental marketing", "Dentistry", "Den", "  Dental   Implants  ", "SEO", 5, None, ""]}

    monkeypatch.setattr(analysis, "generate_json", fake)
    r = client.post("/api/profile/suggest", json={"field": "services", "query": "Den", "have": ["SEO"]})
    assert r.status_code == 200
    assert r.json() == {"items": ["Dental Marketing", "Dentistry", "Dental Implants"], "ai": True}
    assert "FIELD: services" in seen["user"] and "ALREADY CHOSEN: SEO" in seen["user"]


def test_bad_replies_and_bad_input(client, monkeypatch):
    own_key(client)
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: {"items": "not a list"})
    assert client.post("/api/profile/suggest", json={"field": "roles", "query": "cto"}).json() == {"items": [], "ai": True}
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: ["unexpected"])
    assert client.post("/api/profile/suggest", json={"field": "roles", "query": "cto"}).json() == {"items": [], "ai": True}
    assert client.post("/api/profile/suggest", json={"field": "salary", "query": "cto"}).status_code == 422
    assert client.post("/api/profile/suggest", json={"field": "roles", "query": "c"}).status_code == 422
    assert client.post("/api/profile/suggest", json={"field": "roles", "query": "x" * 61}).status_code == 422


def test_free_server_credits_are_not_spent_on_typing_suggestions(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    monkeypatch.setattr(get_settings(), "free_credits", 5)
    other = make_client("free@example.com")  # not the owner, so it would run on the server's key
    called = []
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: called.append(1) or {"items": ["X Y"]})
    assert other.post("/api/profile/suggest", json={"field": "services", "query": "web"}).json() == {"items": [], "ai": False}
    assert called == [] and other.get("/api/settings").json()["credits_left"] == 5


def test_suggestions_are_rate_limited_per_account(client, monkeypatch):
    own_key(client)
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: {"items": ["Alpha Beta"]})
    codes = [client.post("/api/profile/suggest", json={"field": "pains", "query": f"slow{i}"}).status_code for i in range(42)]
    assert codes.count(200) == 40 and codes[-1] == 429
    other = make_client("calm@example.com")
    assert other.post("/api/profile/suggest", json={"field": "pains", "query": "slow"}).status_code == 200  # their own budget
