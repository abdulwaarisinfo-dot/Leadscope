"""Onboarding reads the LinkedIn link through Apify, like adding a lead does. Apify, Apollo and the AI are mocked."""

from app import store
from app.config import get_settings
from app.services import analysis

from .conftest import make_client
from .test_apify import ITEM, URL, FakeApify, add, env, serve  # noqa: F401  (env is a fixture)
from .test_api import configure_ai

BIZ = {"business_name": "Flintel", "sender_name": "Sara Khan", "sender_title": "Head of Operations", "what_we_do": "We help clinics.", "services": ["AI chatbots"],
       "icp": {"industries": [], "roles": [], "company_size": "", "regions": [], "pains": [], "disqualifiers": []},
       "suggestions": {"services": [], "industries": [], "roles": [], "regions": [], "pains": [], "disqualifiers": []}}
BODY = {"linkedin_url": URL, "description": "I run a small studio."}


def run(c, monkeypatch, **body):
    seen = {}

    def fake(cfg, system, user):
        seen["user"] = user
        return BIZ

    monkeypatch.setattr(analysis, "generate_json", fake)
    r = c.post("/api/profile/analyze", json={**BODY, **body})
    return r, seen


def reads(c):
    return c.get("/api/settings").json()["linkedin_reads_used"]


def test_success_reads_the_profile_into_the_prompt(client, env, monkeypatch):
    configure_ai(client)
    fake = serve(monkeypatch, FakeApify())
    other = make_client("a@example.com")
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    r, seen = run(other, monkeypatch)
    d = r.json()
    assert r.status_code == 200 and "LinkedIn profile" in d["read"] and len(fake.inputs) == 1
    assert not any("was read" in n for n in d["notes"])  # the check-mark line says it; no warning-style repeat
    assert "Head of Operations" in seen["user"] and "four-clinic dental group" in seen["user"] and "LUMS" in seen["user"]
    assert "no profile text was pasted" not in seen["user"]
    assert reads(other) == 1


def test_failure_and_not_found_still_succeed_and_are_not_charged(client, env, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    other = make_client("a@example.com")
    serve(monkeypatch, FakeApify(status="FAILED"))
    r, _ = run(other, monkeypatch)
    d = r.json()
    assert r.status_code == 200 and "LinkedIn profile" not in d["read"] and "What you pasted" in d["read"]
    assert any("not read" in n and "Paste your About" in n for n in d["notes"])
    serve(monkeypatch, FakeApify(items=[]))  # nothing readable / not found
    r, _ = run(other, monkeypatch)
    assert r.status_code == 200 and any("not read" in n for n in r.json()["notes"])
    assert reads(other) == 0
    assert "SECRET" not in r.text


def test_limit_hit_says_so_and_continues_with_the_other_sources(client, env, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    monkeypatch.setattr(env, "linkedin_reads_per_day", 0)
    fake = serve(monkeypatch, FakeApify())
    other = make_client("a@example.com")
    r, _ = run(other, monkeypatch)
    d = r.json()
    assert r.status_code == 200 and fake.inputs == [] and "What you pasted" in d["read"]
    assert any("Daily limit reached. Try again tomorrow." in n for n in d["notes"])
    # The owner is never limited.
    r, _ = run(client, monkeypatch)
    assert "LinkedIn profile" in r.json()["read"] and len(fake.inputs) == 1


def test_cache_is_shared_with_adding_a_lead_and_not_charged_twice(client, env, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    fake = serve(monkeypatch, FakeApify())
    other = make_client("a@example.com")
    run(other, monkeypatch)
    run(other, monkeypatch)
    lead = add(other, linkedin_url=URL)
    assert len(fake.inputs) == 1 and reads(other) == 1
    assert lead["full_name"] == "Sara Khan"


def test_apollo_is_the_fallback_when_apify_is_off_or_fails(client, env, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")

    class P:
        name, title, headline, company, company_about, industry, location = "Sara Khan", "COO", "Runs clinics", "Brightline", "", "Health", "Lahore"

    monkeypatch.setattr(analysis, "match_person", lambda key, linkedin_url=None, **k: P())
    client.put("/api/settings", json={"apollo_api_key": "ap-key"})  # the owner's own Apollo key
    monkeypatch.setattr(env, "apify_api_token", "")
    r, seen = run(client, monkeypatch)
    assert "LinkedIn profile" in r.json()["read"] and "Brightline" in seen["user"]
    serve(monkeypatch, FakeApify(status="FAILED"))
    monkeypatch.setattr(env, "apify_api_token", "apify_api_SECRETTOKEN")
    r, seen = run(client, monkeypatch)
    assert "LinkedIn profile" in r.json()["read"] and "Brightline" in seen["user"]


def test_no_apollo_and_no_token_gives_an_accurate_note(client, env, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr(env, "apify_api_token", "")
    r, _ = run(client, monkeypatch)
    assert r.status_code == 200
    assert any("APIFY_API_TOKEN is not set" in n and "Paste your About" in n for n in r.json()["notes"])
    assert not any("does not allow" in n for n in r.json()["notes"])


def test_accounts_do_not_share_reads_or_cache(client, env, monkeypatch):
    configure_ai(client)
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    fake = serve(monkeypatch, FakeApify())
    a, b = make_client("a@example.com"), make_client("b@example.com")
    run(a, monkeypatch)
    run(b, monkeypatch)
    assert len(fake.inputs) == 2 and reads(a) == 1 and reads(b) == 1 and reads(client) == 0
    assert b.get("/api/leads").json() == [] and a.get("/api/leads").json() == []
    new_day = lambda: "2099-01-01"
    monkeypatch.setattr(store, "_utc_day", new_day)
    assert reads(a) == 0
