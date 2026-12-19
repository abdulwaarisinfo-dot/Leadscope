"""A poor-fit hit (score capped at 25) must be backed by a short quote copied from what the AI was given."""

from app.services import prompts

from .conftest import make_client
from .test_api import GOOD, SCORECARD, add_lead

BASE = 84  # the score with this test's empty ICP and the shared SCORECARD, when nothing caps it
SIGN = "Companies not looking for AI solutions"
TEXT_WITH_SIGN = """Priya Nair
Founder at CareerLift
Dubai, UAE
About: We are not interested in AI. Our team does everything by hand and we like it that way."""
TEXT_NO_SIGN = """Priya Nair
Founder at CareerLift
Dubai, UAE
About: Helping graduates find their first job in tech."""


def setup(client, monkeypatch, **fields):
    client.put("/api/profile", json={"business_name": "Acme", "onboarded": True, "icp": {
        "industries": [], "roles": [], "company_size": "", "regions": [], "pains": [], "disqualifiers": [SIGN]}})
    client.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-test"})
    monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: {**GOOD, "scorecard": SCORECARD, **fields})
    monkeypatch.setattr("app.services.analysis.generate_text", lambda *a, **k: "yes")  # the meaning check agrees


def run(client, text, n):
    return client.get(f"/api/leads/{add_lead(client, profile_text=text, linkedin_url=f'https://linkedin.com/in/p{n}')['id']}").json()["analysis"]


def test_hit_with_a_real_quote_is_capped_and_shown(client, monkeypatch):
    setup(client, monkeypatch, disqualifier_hit=SIGN, disqualifier_evidence="We are NOT interested   in AI")  # case and spacing are fine
    a = run(client, TEXT_WITH_SIGN, 1)
    assert a["fit_score"] == 25 and a["disqualifier_hit"] == SIGN
    assert any(n == f"Matches a poor-fit sign you listed: {SIGN}." for n in a["score_notes"])
    assert any(n.startswith('Their words: "We are NOT interested') for n in a["score_notes"])


def test_hit_without_a_quote_is_dropped(client, monkeypatch):
    setup(client, monkeypatch, disqualifier_hit=SIGN, disqualifier_evidence="")
    a = run(client, TEXT_NO_SIGN, 2)
    assert a["disqualifier_hit"] == "" and a["disqualifier_evidence"] == "" and a["fit_score"] == BASE
    assert not any("poor-fit" in n or "Their words" in n for n in a["score_notes"])


def test_hit_with_a_quote_not_in_the_text_is_dropped(client, monkeypatch):
    setup(client, monkeypatch, disqualifier_hit=SIGN, disqualifier_evidence="We are not interested in AI")
    a = run(client, TEXT_NO_SIGN, 3)  # that sentence is not in this profile
    assert a["disqualifier_hit"] == "" and a["disqualifier_evidence"] == "" and a["fit_score"] == BASE
    assert not any("poor-fit" in n for n in a["score_notes"])


def test_quote_of_twenty_words_or_more_is_dropped(client, monkeypatch):
    long = "We are not interested in AI and our team does everything by hand and we like it that way for all of the years"
    assert len(long.split()) >= 20
    setup(client, monkeypatch, disqualifier_hit=SIGN, disqualifier_evidence=long)
    a = run(client, TEXT_WITH_SIGN.replace("We are not interested in AI. Our team does everything by hand and we like it that way.", long + "."), 4)
    assert a["disqualifier_hit"] == "" and a["fit_score"] == BASE


def test_unknown_need_alone_never_triggers_a_hit(client, monkeypatch):
    card = [{**c, "level": "unknown", "note": "No evidence"} if c["key"] == "need" else c for c in SCORECARD]
    monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: {**GOOD, "scorecard": card, "disqualifier_hit": SIGN, "disqualifier_evidence": "No evidence of a need"})
    client.put("/api/profile", json={"business_name": "Acme", "onboarded": True, "icp": {"industries": [], "roles": [], "company_size": "", "regions": [], "pains": [], "disqualifiers": [SIGN]}})
    client.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-test"})
    a = run(client, TEXT_NO_SIGN, 5)
    assert a["disqualifier_hit"] == "" and not any("poor-fit" in n for n in a["score_notes"])
    # and the prompt says so
    assert "absence of information must never count" in prompts.ANALYSIS_SYSTEM.lower()


def test_what_to_offer_is_advice_not_first_person():
    line = next(l for l in prompts.ANALYSIS_SYSTEM.splitlines() if "offer: never empty" in l)
    assert "never in the first person" in line and "would offer" not in line


def test_works_for_a_normal_account_too(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    other = make_client("normal2@example.com")
    setup(other, monkeypatch, disqualifier_hit=SIGN, disqualifier_evidence="We are not interested in AI")
    other.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": ""})
    assert run(other, TEXT_WITH_SIGN, 6)["fit_score"] == 25
