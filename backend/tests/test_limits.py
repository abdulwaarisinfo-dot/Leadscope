"""Every account works on the server's keys, within daily limits. Apify and the AI are mocked: no network, no cost."""

import json

import pytest

from app import store
from app.config import get_settings
from app.services import analysis

from .conftest import make_client
from .test_api import GOOD
from .test_apify import ITEM, URL, FakeApify, add, env, serve  # noqa: F401  (env is a fixture)

U2 = "https://www.linkedin.com/in/second-person"
U3 = "https://www.linkedin.com/in/third-person"


def item_for(slug: str) -> dict:
    return {**ITEM, "firstName": slug.title(), "publicIdentifier": slug}


def used(c) -> dict:
    return c.get("/api/settings").json()


def test_a_non_owner_account_reads_linkedin_with_only_a_link(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    other = make_client("someone@example.com")
    lead = add(other, linkedin_url=URL)
    assert len(fake.inputs) == 1
    assert lead["full_name"] == "Sara Khan" and lead["company_name"] == "Brightline Dental" and lead["analysis_status"] == "done"
    assert any(a["kind"] == "profile_fetched" for a in lead["activities"])
    assert not any("owner" in a["note"] for a in lead["activities"])
    assert used(other)["linkedin_reads_used"] == 1 and used(other)["linkedin_reads_limit"] == 10


def test_linkedin_reads_are_limited_per_day_and_reset(client, env, monkeypatch):
    monkeypatch.setattr(env, "linkedin_reads_per_day", 2)
    fake = serve(monkeypatch, FakeApify())
    other = make_client("someone@example.com")
    add(other, linkedin_url=URL)
    add(other, linkedin_url=U2)
    third = add(other, linkedin_url=U3)
    assert len(fake.inputs) == 2  # the third never reached Apify
    note = [a["note"] for a in third["activities"] if a["kind"] == "profile_fetch_skipped"][0]
    assert note.startswith("Daily limit reached. Try again tomorrow.")
    assert any("Daily limit reached. Try again tomorrow." in g for g in third["analysis"]["data_gaps"])
    assert third["analysis_status"] == "done" and third["full_name"] == ""  # nothing invented
    assert used(other)["linkedin_reads_used"] == 2
    # A new day starts from zero.
    monkeypatch.setattr(store, "_utc_day", lambda: "2099-01-01")
    assert used(other)["linkedin_reads_used"] == 0
    r = other.post(f"/api/leads/{third['id']}/analyze")
    assert r.status_code in (200, 202), r.text
    assert len(fake.inputs) == 3 and used(other)["linkedin_reads_used"] == 1


def test_the_owner_is_never_limited(client, env, monkeypatch):
    monkeypatch.setattr(env, "linkedin_reads_per_day", 1)
    fake = serve(monkeypatch, FakeApify())
    for u in (URL, U2, U3):
        add(client, linkedin_url=u)
    assert len(fake.inputs) == 3
    s = used(client)
    assert s["linkedin_reads_limit"] is None and s["ai_actions_limit"] is None


def test_a_failed_or_empty_read_is_not_charged(client, env, monkeypatch):
    other = make_client("someone@example.com")
    serve(monkeypatch, FakeApify(status="FAILED"))
    add(other, linkedin_url=URL)
    assert used(other)["linkedin_reads_used"] == 0
    serve(monkeypatch, FakeApify(items=[]))  # not found / nothing readable
    lead = add(other, linkedin_url=U2)
    assert used(other)["linkedin_reads_used"] == 0
    assert lead["analysis"]["fit_score"] <= 10 and lead["full_name"] == ""
    serve(monkeypatch, FakeApify())  # a good read is charged
    add(other, linkedin_url=U3)
    assert used(other)["linkedin_reads_used"] == 1


def test_a_profile_already_read_is_reused_not_read_or_charged_again(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    other = make_client("someone@example.com")
    first = add(other, linkedin_url=URL)
    assert len(fake.inputs) == 1 and used(other)["linkedin_reads_used"] == 1
    # Running the analysis again on the same lead.
    other.post(f"/api/leads/{first['id']}/analyze")
    assert len(fake.inputs) == 1
    # Deleting the lead and adding the same link again: the account's own copy is reused.
    assert other.delete(f"/api/leads/{first['id']}").status_code == 204
    again = add(other, linkedin_url=URL)
    assert len(fake.inputs) == 1 and used(other)["linkedin_reads_used"] == 1
    assert again["full_name"] == "Sara Khan"
    assert any(a["kind"] == "profile_fetched" and "reused" in a["note"] for a in again["activities"])


def test_the_read_cache_is_per_account(client, env, monkeypatch):
    fake = serve(monkeypatch, FakeApify())
    a, b = make_client("a@example.com"), make_client("b@example.com")
    add(a, linkedin_url=URL)
    add(b, linkedin_url=URL)
    assert len(fake.inputs) == 2  # b never sees a's copy
    assert used(a)["linkedin_reads_used"] == 1 and used(b)["linkedin_reads_used"] == 1
    assert used(client)["linkedin_reads_used"] == 0


def test_isolation_holds_with_shared_server_keys(client, env, monkeypatch):
    serve(monkeypatch, FakeApify())
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server-SECRET7777")
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: GOOD)
    a, b = make_client("a@example.com"), make_client("b@example.com")
    lead = add(a, linkedin_url=URL)
    assert lead["analysis_status"] == "done"
    assert b.get("/api/leads").json() == [] and client.get("/api/leads").json() == []
    assert b.get(f"/api/leads/{lead['id']}").status_code == 404
    for c in (a, b, client):
        t = c.get("/api/settings").text if c is not client else ""
        assert "7777" not in t and "apify_api" not in t and "SECRETTOKEN" not in t
    assert "7777" not in json.dumps(lead) and "SECRETTOKEN" not in json.dumps(lead)


def test_ai_limit_counts_each_account_separately_and_resets(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    monkeypatch.setattr(get_settings(), "ai_actions_per_day", 1)
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: GOOD)
    a, b = make_client("a@example.com"), make_client("b@example.com")
    assert add(a, linkedin_url=URL)["analysis_status"] == "done"
    blocked = add(a, linkedin_url=U2)
    assert blocked["analysis_status"] == "failed" and blocked["analysis_error"] == "Daily limit reached. Try again tomorrow."
    assert add(b, linkedin_url=U2)["analysis_status"] == "done"  # b has its own allowance
    monkeypatch.setattr(store, "_utc_day", lambda: "2099-01-01")
    assert used(a)["ai_actions_used"] == 0


def test_coach_and_profile_builder_hit_the_same_ai_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    monkeypatch.setattr(get_settings(), "ai_actions_per_day", 1)
    monkeypatch.setattr(analysis, "generate_json", lambda *a, **k: GOOD)
    monkeypatch.setattr("app.routes.coach.generate_text", lambda *a, **k: "Reply with a short question.")
    a = make_client("a@example.com")
    lead = add(a, linkedin_url=URL)  # uses the one action
    r = a.post(f"/api/leads/{lead['id']}/coach", json={"message": "They said maybe later", "kind": "client_reply"})
    assert r.status_code == 429 and r.json()["detail"] == "Daily limit reached. Try again tomorrow."
    r = a.post("/api/profile/analyze", json={"description": "We build AI receptionists for clinics."})
    assert r.status_code == 429 and r.json()["detail"] == "Daily limit reached. Try again tomorrow."
    assert a.post("/api/settings/test-llm").status_code == 429


def test_the_server_key_is_not_hinted_and_the_model_cannot_be_upgraded_on_it(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server-ABCD1234")
    monkeypatch.setattr(get_settings(), "llm_model", "gpt-4o-mini")
    a = make_client("a@example.com")
    a.put("/api/settings", json={"llm_model": "very-expensive-model"})
    s = a.get("/api/settings")
    assert "1234" not in s.text and s.json()["llm_key_hint"] == ""
    assert s.json()["llm_model"] == "gpt-4o-mini"
    a.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-own-9999"})
    assert a.get("/api/settings").json()["llm_model"] == "very-expensive-model"  # their own key, their own choice


def test_demo_mode_only_when_the_server_has_no_ai_key(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    a = make_client("a@example.com")
    assert a.get("/api/settings").json()["demo_mode"] is True
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    assert a.get("/api/settings").json()["demo_mode"] is False


def test_reserving_never_goes_past_the_limit(client):
    from app.store import Db, get_database
    db = Db(get_database())
    db.uid = 1
    results = [db.usage_reserve("ai_actions", 3) for _ in range(8)]
    assert results.count(True) == 3 and db.usage_today()["ai_actions"] == 3
    db.usage_refund("ai_actions")
    assert db.usage_reserve("ai_actions", 3) is True and db.usage_reserve("ai_actions", 3) is False
    assert db.usage_reserve("ai_actions", 0) is False


def test_old_credit_data_is_ignored_and_deleting_an_account_removes_usage(client, env, monkeypatch):
    from app.store import get_database
    serve(monkeypatch, FakeApify())
    other = make_client("someone@example.com")
    uid = other.get("/api/auth/me").json()["id"]
    get_database().users.update_one({"_id": uid}, {"$set": {"credits_used": 999}})  # left over from the free-credit version
    assert add(other, linkedin_url=URL)["analysis_status"] == "done"
    d = get_database()
    assert d.usage.count_documents({"user_id": uid}) == 1 and d.profile_cache.count_documents({"user_id": uid}) == 1
    r = other.request("DELETE", "/api/auth/account", json={"password": "correct-horse-2"})
    assert r.status_code == 204
    assert d.usage.count_documents({"user_id": uid}) == 0 and d.profile_cache.count_documents({"user_id": uid}) == 0
