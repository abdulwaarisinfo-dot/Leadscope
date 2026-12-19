"""A "peer" verdict (score capped at 30, no pitch) must be backed by a short quote copied from what the AI was given."""

from .test_api import GOOD, SCORECARD, _icp_profile, add_lead

CTO_TEXT = """Leonardo Meza M.
Co-Founder & CTO at BlueCorgi
San Francisco, California
About: Building BlueCorgi, the largest hub for productivity digital tools."""

SOCIAL_TEXT = """Dana Reyes
Founder at AC Clinics
Manchester, United Kingdom
About: AC Clinics provides social services and support for disadvantaged people."""

AGENCY_TEXT = """Omar Sheikh
Founder at Northwind Studio
Karachi, Pakistan
About: I build AI automations for businesses, from WhatsApp bots to lead follow-up."""


def serve(monkeypatch, **fields):
    monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: {**GOOD, "scorecard": SCORECARD, **fields})


def run(client, text, url):
    return client.get(f"/api/leads/{add_lead(client, profile_text=text, linkedin_url=url)['id']}").json()["analysis"]


def test_cto_of_a_different_kind_of_company_stays_buyer(client, monkeypatch):
    _icp_profile(client)
    # The model says peer because of the title and gives no quote.
    serve(monkeypatch, prospect_type="peer", peer_evidence="")
    a = run(client, CTO_TEXT, "https://linkedin.com/in/leo")
    assert a["prospect_type"] == "buyer" and a["fit_score"] == 89
    assert not any("Peer" in n for n in a["score_notes"])
    # A quote about their own product is real text, but the model is still free to call it peer; the quote must exist, and this one does not prove it
    serve(monkeypatch, prospect_type="peer", peer_evidence="we sell AI automation to clients")
    a = run(client, CTO_TEXT, "https://linkedin.com/in/leo2")
    assert a["prospect_type"] == "buyer" and a["peer_evidence"] == ""


def test_social_services_founder_stays_buyer(client, monkeypatch):
    _icp_profile(client)
    serve(monkeypatch, prospect_type="peer", peer_evidence="Founder at AC Clinics provides AI automation")
    a = run(client, SOCIAL_TEXT, "https://linkedin.com/in/dana")
    assert a["prospect_type"] == "buyer" and a["fit_score"] == 89 and a["peer_evidence"] == ""


def test_real_quote_makes_a_peer_and_is_shown(client, monkeypatch):
    _icp_profile(client)
    monkeypatch.setattr("app.services.analysis.generate_text", lambda *a, **k: "yes")  # the meaning check agrees
    serve(monkeypatch, prospect_type="peer", peer_evidence="I BUILD AI automations   for businesses")  # case and spacing differences are fine
    a = run(client, AGENCY_TEXT, "https://linkedin.com/in/omar")
    assert a["prospect_type"] == "peer" and a["fit_score"] == 30
    assert any("Peer, not a buyer" in n for n in a["score_notes"])
    assert any(n.startswith('Their words: "I BUILD AI automations') for n in a["score_notes"])  # the quote is shown next to the note


def test_quote_not_in_the_text_is_rejected_and_no_cap(client, monkeypatch):
    _icp_profile(client)
    serve(monkeypatch, prospect_type="peer", peer_evidence="We are a full-service AI automation agency")
    a = run(client, AGENCY_TEXT, "https://linkedin.com/in/omar2")
    assert a["prospect_type"] == "buyer" and a["peer_evidence"] == "" and a["fit_score"] == 89
    assert not any("Peer" in n or "Their words" in n for n in a["score_notes"])


def test_quote_of_twenty_words_or_more_is_rejected(client, monkeypatch):
    _icp_profile(client)
    long = "I build AI automations for businesses, from WhatsApp bots to lead follow-up and a lot more besides that list today"
    text = AGENCY_TEXT.replace("I build AI automations for businesses, from WhatsApp bots to lead follow-up.", long + ".")
    assert len(long.split()) >= 20
    serve(monkeypatch, prospect_type="peer", peer_evidence=long)
    a = run(client, text, "https://linkedin.com/in/omar3")
    assert a["prospect_type"] == "buyer"
