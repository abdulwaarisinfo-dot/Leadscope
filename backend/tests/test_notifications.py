from .test_apify import add, env  # noqa: F401  (env is a fixture)


def _lead(client, slug):
    return client.post("/api/leads", json={"linkedin_url": f"https://www.linkedin.com/in/{slug}", "full_name": slug.title(), "profile_text": "Founder at Acme. We run a small travel agency in Leeds and want more bookings from search."}).json()


def test_feed_shows_what_happened_newest_first(client):
    lead = _lead(client, "nora-one")
    client.post(f"/api/leads/{lead['id']}/actions", json={"action": "invite_sent"})
    r = client.get("/api/notifications")
    assert r.status_code == 200
    items = r.json()
    kinds = [i["kind"] for i in items]
    assert "created" in kinds and "invite_sent" in kinds
    assert kinds.index("invite_sent") < kinds.index("created")  # newest first
    first = items[0]
    assert first["lead_id"] == lead["id"] and first["lead_name"] and first["title"]


def test_feed_hides_internal_diagnostics_and_other_accounts(client):
    lead = _lead(client, "nora-two")
    items = client.get("/api/notifications").json()
    assert all(i["kind"] not in ("profile_fetch_diag", "profile_fetch_skipped") for i in items)
    assert all(i["lead_id"] == lead["id"] for i in items)
