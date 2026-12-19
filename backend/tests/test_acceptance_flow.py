"""One-click request tracking: undo, and marking acceptances from the person's own LinkedIn Connections file."""

from datetime import timedelta

from .test_apify import add, env  # noqa: F401  (env is a fixture)

HEADER = 'Notes:\n"When exporting your connections, you may notice that some of the email addresses are missing."\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n'


def _lead(client, slug, **kw):
    return client.post("/api/leads", json={"linkedin_url": f"https://www.linkedin.com/in/{slug}", "full_name": slug.title(), "profile_text": "Founder at Acme. We run a small travel agency in Leeds and want more bookings from search.", **kw}).json()


def _act(client, lead_id, action, **kw):
    return client.post(f"/api/leads/{lead_id}/actions", json={"action": action, **kw})


def _upload(client, text):
    return client.post("/api/leads/connections", files={"file": ("Connections.csv", text.encode(), "text/csv")})


def test_undo_clears_a_request_marked_sent_by_mistake(client):
    lead = _lead(client, "ana-one")
    r = _act(client, lead["id"], "invite_sent")
    assert r.status_code == 200 and r.json()["invite_sent_at"]
    r = _act(client, lead["id"], "undo_invite")
    d = r.json()
    assert r.status_code == 200 and d["invite_sent_at"] is None and d["activities"][0]["note"] == "Request sent was undone"
    assert _act(client, lead["id"], "undo_invite").status_code == 409  # nothing left to undo


def test_undo_is_refused_once_they_accepted(client):
    lead = _lead(client, "ana-two")
    _act(client, lead["id"], "invite_sent")
    _act(client, lead["id"], "accepted")
    r = _act(client, lead["id"], "undo_invite")
    assert r.status_code == 409 and "Too late" in r.json()["detail"]


def test_connections_file_marks_waiting_requests_as_accepted(client):
    a, b, c = _lead(client, "ana-three"), _lead(client, "ben-three"), _lead(client, "cy-three")
    _act(client, a["id"], "invite_sent")
    _act(client, b["id"], "invite_sent")  # not in the file: stays waiting
    # c never had a request marked, but is in the file
    csv_text = HEADER + "Ana,Three,https://www.linkedin.com/in/ana-three/,,Acme,Founder,19 Dec 2099\nCy,Three,https://www.linkedin.com/in/CY-THREE,,Acme,CEO,01 Jan 2020\nZed,Other,https://www.linkedin.com/in/zed-other,,X,Y,02 Feb 2021\n"
    r = _upload(client, csv_text)
    assert r.status_code == 200 and r.json() == {"marked_accepted": 1, "already_connected": 1, "in_file": 3}
    da = client.get(f"/api/leads/{a['id']}").json()
    assert da["accepted_at"] and da["stage"] == "connected" and da["next_action"] == "send_message"
    assert "found in your Connections file" in da["activities"][0]["note"]
    assert client.get(f"/api/leads/{b['id']}").json()["accepted_at"] is None
    dc = client.get(f"/api/leads/{c['id']}").json()
    assert dc["accepted_at"] is None and dc["invite_sent_at"] is None  # no request waiting: left alone
    assert _upload(client, csv_text).json()["marked_accepted"] == 0  # running it again changes nothing


def test_a_closed_lead_stays_closed(client):
    lead = _lead(client, "dee-four")
    _act(client, lead["id"], "invite_sent")
    _act(client, lead["id"], "lost")
    r = _upload(client, HEADER + "Dee,Four,https://www.linkedin.com/in/dee-four,,A,B,01 Jan 2024\n")
    assert r.json()["marked_accepted"] == 0 and client.get(f"/api/leads/{lead['id']}").json()["accepted_at"] is None


def test_a_wrong_file_is_refused_with_a_clear_message(client):
    r = _upload(client, "name,email\nAna,a@b.com\n")
    assert r.status_code == 422 and "Connections file" in r.json()["detail"]


def test_each_account_only_changes_its_own_leads(client):
    from .conftest import make_client

    lead = _lead(client, "eve-five")
    _act(client, lead["id"], "invite_sent")
    other = make_client("other@example.com")
    r = _upload(other, HEADER + "Eve,Five,https://www.linkedin.com/in/eve-five,,A,B,01 Jan 2024\n")
    assert r.status_code == 200 and r.json()["marked_accepted"] == 0
    assert client.get(f"/api/leads/{lead['id']}").json()["accepted_at"] is None
