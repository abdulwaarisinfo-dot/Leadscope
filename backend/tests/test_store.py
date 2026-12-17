"""The MongoDB layer itself: isolation, partial saves, ids, and the copy from the old SQL database."""

import json
import sqlite3
from datetime import datetime

import pytest

from app.config import get_settings
from app.legacy_import import import_legacy_sql
from app.models import Lead, User
from app.store import Db, get_database

from .conftest import PROFILE_TEXT, make_client


def d():
    return get_database()


def test_a_scoped_handle_never_sees_another_accounts_leads(client):
    other = make_client()
    lead_id = client.post("/api/leads", json={"profile_text": PROFILE_TEXT}).json()["id"]
    uid_owner = client.get("/api/auth/me").json()["id"]
    uid_other = other.get("/api/auth/me").json()["id"]
    assert Db(d(), uid_owner).get_lead(lead_id) is not None
    assert Db(d(), uid_other).get_lead(lead_id) is None
    assert Db(d(), uid_other).search_leads() == []
    assert Db(d(), uid_other).find_duplicate("", "x@y.com") is None
    with pytest.raises(RuntimeError):
        Db(d()).get_lead(lead_id)  # no account, no query
    with pytest.raises(RuntimeError):
        Db(d()).search_leads()
    with pytest.raises(RuntimeError):
        Db(d()).get_or_create_profile()


def test_saving_one_field_does_not_overwrite_another_writers_change(client):
    lead_id = client.post("/api/leads", json={"profile_text": PROFILE_TEXT}).json()["id"]
    uid = client.get("/api/auth/me").json()["id"]
    a, b = Db(d(), uid), Db(d(), uid)
    la, lb = a.get_lead(lead_id), b.get_lead(lead_id)
    la.notes = "edited by the user"
    lb.analysis_error = "set by the background worker"
    a.commit()
    b.commit()
    row = d().leads.find_one({"_id": lead_id})
    assert row["notes"] == "edited by the user" and row["analysis_error"] == "set by the background worker"


def test_activities_and_chat_are_appended_not_rewritten(client):
    lead_id = client.post("/api/leads", json={"profile_text": PROFILE_TEXT}).json()["id"]
    uid = client.get("/api/auth/me").json()["id"]
    a, b = Db(d(), uid), Db(d(), uid)
    la, lb = a.get_lead(lead_id), b.get_lead(lead_id)
    a.log(la, "note_a", "from a")
    b.log(lb, "note_b", "from b")
    a.commit()
    b.commit()
    kinds = [x["kind"] for x in d().leads.find_one({"_id": lead_id})["activities"]]
    assert "note_a" in kinds and "note_b" in kinds and kinds[-1] == "created"  # newest first, nothing lost
    ids = [x["id"] for x in d().leads.find_one({"_id": lead_id})["activities"]]
    assert len(ids) == len(set(ids))

    fresh = Db(d(), uid)
    lead = fresh.get_lead(lead_id)
    fresh.add_chat(lead, "user", "question", "one")
    fresh.commit()
    fresh.clear_chat(lead)
    fresh.add_chat(lead, "user", "question", "two")
    fresh.commit()
    assert [m["content"] for m in d().leads.find_one({"_id": lead_id})["chat"]] == ["two"]


def test_email_is_unique_in_the_database_even_if_the_route_check_is_bypassed(anon):
    anon.post("/api/auth/signup", json={"email": "Same@Example.com", "password": "longenough1"})
    assert d().users.find_one({"email": "same@example.com"})
    db = Db(d())
    db.add(User(email="same@example.com", name="dupe", password_hash="x"))
    from pymongo.errors import DuplicateKeyError

    with pytest.raises(DuplicateKeyError):
        db.commit()
    assert d().users.count_documents({}) == 1


def test_ids_stay_numbers_and_never_repeat(client):
    ids = [client.post("/api/leads", json={"profile_text": PROFILE_TEXT + str(i), "full_name": f"N{i}", "company_name": "C"}).json()["id"] for i in range(5)]
    assert all(isinstance(i, int) for i in ids) and len(set(ids)) == 5
    client.delete(f"/api/leads/{ids[-1]}")
    new = client.post("/api/leads", json={"profile_text": PROFILE_TEXT + "z", "full_name": "Z", "company_name": "C"}).json()["id"]
    assert new > ids[-1]  # a deleted id is never handed out again


def test_search_treats_special_characters_as_text(client):
    client.post("/api/leads", json={"profile_text": PROFILE_TEXT, "full_name": "Sara (CEO) [x]+", "company_name": "Acme"})
    assert len(client.get("/api/leads", params={"q": "(CEO) [x]+"}).json()) == 1
    assert client.get("/api/leads", params={"q": ".*"}).json() == []
    assert len(client.get("/api/leads", params={"q": "ACME"}).json()) == 1


def test_a_document_missing_new_fields_still_loads(client):
    d().leads.insert_one({"_id": 999, "user_id": client.get("/api/auth/me").json()["id"], "full_name": "Old shape", "created_at": datetime(2026, 1, 1)})
    r = client.get("/api/leads/999")
    assert r.status_code == 200 and r.json()["full_name"] == "Old shape" and r.json()["stage"] == "new"


# ---------- copy from the old SQL database ----------

V04 = """
CREATE TABLE kv (key VARCHAR(80) PRIMARY KEY, value TEXT, secret BOOLEAN);
CREATE TABLE business_profile (id INTEGER PRIMARY KEY, business_name TEXT, services JSON, icp JSON, onboarded BOOLEAN, tone TEXT, updated_at DATETIME);
CREATE TABLE leads (id INTEGER PRIMARY KEY, created_at DATETIME, updated_at DATETIME, full_name TEXT, email TEXT, analysis JSON, analysis_status TEXT, stage TEXT, followups_sent INTEGER, invite_sent_at DATETIME);
CREATE TABLE activities (id INTEGER PRIMARY KEY, lead_id INTEGER, created_at DATETIME, kind TEXT, note TEXT);
CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, lead_id INTEGER, created_at DATETIME, role TEXT, kind TEXT, content TEXT, data JSON);
"""


def make_old_db(path):
    con = sqlite3.connect(path)
    con.executescript(V04)
    con.execute("INSERT INTO business_profile VALUES (1,'Old Co','[\"AI\"]','{\"industries\":[\"Dental\"]}',1,'Warm','2026-01-02 03:04:05')")
    con.execute("INSERT INTO leads VALUES (7,'2026-01-01 10:00:00','2026-01-01 11:00:00','Sara Khan','sara@x.com',?, 'done','contacted',1,'2026-01-03 09:00:00')", (json.dumps({"fit_score": 81}),))
    con.execute("INSERT INTO leads VALUES (9,'2026-01-05 10:00:00','2026-01-05 11:00:00','Ali','',NULL,'none','new',0,NULL)")
    con.execute("INSERT INTO activities VALUES (3,7,'2026-01-01 10:00:00','created','Added from paste')")
    con.execute("INSERT INTO activities VALUES (4,7,'2026-01-03 09:00:00','invite_sent','Invite sent')")
    con.execute("INSERT INTO chat_messages VALUES (5,7,'2026-01-04 10:00:00','user','client_reply','hello',NULL)")
    con.execute("INSERT INTO chat_messages VALUES (6,7,'2026-01-04 10:01:00','assistant','coach','say this','{\"answer\":\"x\"}')")
    con.execute("INSERT INTO kv VALUES ('apollo_api_key','plain',0)")
    con.commit()
    con.close()


def test_old_single_user_database_is_copied_and_claimed_by_the_first_signup(anon, tmp_path, monkeypatch):
    db_file = tmp_path / "old.db"
    make_old_db(db_file)
    monkeypatch.setattr(get_settings(), "legacy_database_url", f"sqlite:///{db_file}")
    counts = import_legacy_sql(d())
    assert counts == {"users": 0, "profiles": 1, "leads": 2, "settings": 1}
    assert import_legacy_sql(d()) is None  # runs once

    r = anon.post("/api/auth/signup", json={"email": "me@example.com", "password": "longenough1"})
    assert r.status_code == 200 and r.json()["user"]["is_admin"] is True
    leads = anon.get("/api/leads").json()
    assert {x["full_name"] for x in leads} == {"Sara Khan", "Ali"}
    detail = anon.get("/api/leads/7").json()
    assert detail["analysis"]["fit_score"] == 81 and [a["kind"] for a in detail["activities"]] == ["invite_sent", "created"]
    assert [m["content"] for m in anon.get("/api/leads/7/coach").json()] == ["hello", "say this"]
    assert anon.get("/api/leads/7/coach").json()[1]["data"] == {"answer": "x"}
    prof = anon.get("/api/profile").json()
    assert prof["business_name"] == "Old Co" and prof["services"] == ["AI"] and prof["icp"]["industries"] == ["Dental"]
    assert anon.get("/api/settings").json()["apollo_configured"] is True
    # New rows continue after the imported ids.
    new = anon.post("/api/leads", json={"profile_text": PROFILE_TEXT}).json()
    assert new["id"] > 9
    anon.post("/api/leads/7/actions", json={"action": "replied"})
    assert max(a["id"] for a in anon.get("/api/leads/7").json()["activities"]) > 4


def test_import_is_skipped_when_mongodb_already_has_data(anon, tmp_path, monkeypatch):
    anon.post("/api/auth/signup", json={"email": "me@example.com", "password": "longenough1"})
    db_file = tmp_path / "old.db"
    make_old_db(db_file)
    monkeypatch.setattr(get_settings(), "legacy_database_url", f"sqlite:///{db_file}")
    assert import_legacy_sql(d()) is None
    assert d().leads.count_documents({}) == 0


def test_a_broken_legacy_url_fails_loudly(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "legacy_database_url", "sqlite:////nonexistent-dir/none.db")
    with pytest.raises(RuntimeError, match="Copying your old database"):
        import_legacy_sql(d())
    assert d().meta.find_one({"_id": "legacy_import"}) is None  # not marked done, so it retries next start


def test_id_clash_is_told_apart_from_a_unique_field_clash():
    from pymongo.errors import DuplicateKeyError

    from app.store import _is_id_clash

    assert _is_id_clash(DuplicateKeyError("E11000 duplicate key error collection: leadscope.leads index: _id_ dup key: { _id: 5 }"))
    assert not _is_id_clash(DuplicateKeyError("E11000 duplicate key error collection: leadscope.users index: email_1 dup key: { email: \"a@b.co\" }"))
    assert not _is_id_clash(DuplicateKeyError("E11000 duplicate key error collection: leadscope.profiles index: user_id_1 dup key: { user_id: 5 }"))
