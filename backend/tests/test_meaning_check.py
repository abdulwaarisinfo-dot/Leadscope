"""A real quote is not enough: a second, short AI check must say the quote MEANS what the verdict needs.
The AI is mocked (no network, no cost). Employment-type words are never a company name."""

import pytest

from app.services import apify
from app.services.llm import LLMError

from .conftest import make_client
from .test_api import GOOD, SCORECARD, _icp_profile, add_lead
from .test_apify import FakeApify, add, env, serve  # noqa: F401  (env is a fixture)

MARIA = """Maria Anosova
ProductHunt Jedi Master
About: Valuing and creating user experiences. Exploring the world of AI."""
OMAR = """Omar Sheikh
Founder at Northwind Studio
About: I build AI automations for businesses, from WhatsApp bots to lead follow-up."""
SIGN = "Companies not looking for AI solutions"
BASE = 89  # the score with the shared ICP and SCORECARD when nothing caps it


class Checker:
    """Stands in for the yes/no AI call and remembers what it was asked."""

    def __init__(self, answer="no"):
        self.answer, self.asked = answer, []

    def __call__(self, cfg, system, messages, max_tokens=2000):
        self.asked.append(messages[0]["content"])
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def run(client, text, n):
    return client.get(f"/api/leads/{add_lead(client, profile_text=text, linkedin_url=f'https://linkedin.com/in/m{n}')['id']}").json()["analysis"]


def serve_ai(monkeypatch, checker, **fields):
    monkeypatch.setattr("app.services.analysis.generate_json", lambda *a, **k: {**GOOD, "scorecard": SCORECARD, **fields})
    monkeypatch.setattr("app.services.analysis.generate_text", checker)


def test_a_real_quote_about_interest_is_not_a_peer(client, monkeypatch):
    _icp_profile(client)
    ck = Checker("no")
    serve_ai(monkeypatch, ck, prospect_type="peer", peer_evidence="Exploring the world of AI")
    a = run(client, MARIA, 1)
    assert a["prospect_type"] == "buyer" and a["peer_evidence"] == "" and a["fit_score"] == BASE
    assert not any("Peer" in n or "Their words" in n for n in a["score_notes"])
    assert len(ck.asked) == 1 and "Exploring the world of AI" in ck.asked[0]
    assert "Valuing and creating user experiences" not in ck.asked[0] and "Maria" not in ck.asked[0]  # only the quote and what the user sells


def test_selling_the_same_service_is_a_peer_and_capped(client, monkeypatch):
    _icp_profile(client)
    ck = Checker("Yes")
    serve_ai(monkeypatch, ck, prospect_type="peer", peer_evidence="I build AI automations for businesses")
    a = run(client, OMAR, 2)
    assert a["prospect_type"] == "peer" and a["fit_score"] == 30 and len(ck.asked) == 1
    assert any(n.startswith('Their words: "I build AI automations') for n in a["score_notes"])


@pytest.mark.parametrize("answer", [LLMError("AI is down"), RuntimeError("anything"), "", "maybe", "I think yes", "no."])
def test_a_failed_or_unclear_check_means_buyer(client, monkeypatch, answer):
    _icp_profile(client)
    serve_ai(monkeypatch, Checker(answer), prospect_type="peer", peer_evidence="I build AI automations for businesses")
    a = run(client, OMAR, 3)
    assert a["prospect_type"] == "buyer" and a["fit_score"] == BASE and a["peer_evidence"] == ""


def test_no_extra_call_when_nothing_to_check(client, monkeypatch):
    _icp_profile(client)
    ck = Checker("yes")
    serve_ai(monkeypatch, ck, prospect_type="buyer")
    assert run(client, OMAR, 4)["fit_score"] == BASE and ck.asked == []
    serve_ai(monkeypatch, ck, prospect_type="peer", peer_evidence="a sentence that is not in the profile")  # fails the text check first
    assert run(client, OMAR, 5)["prospect_type"] == "buyer" and ck.asked == []


def test_poor_fit_hit_needs_the_meaning_check_too(client, monkeypatch):
    client.put("/api/profile", json={"business_name": "Acme", "onboarded": True, "icp": {"industries": [], "roles": [], "company_size": "", "regions": [], "pains": [], "disqualifiers": [SIGN]}})
    client.put("/api/settings", json={"llm_provider": "openai", "llm_api_key": "sk-test"})
    text = "Priya Nair\nFounder at CareerLift\nAbout: We do everything by hand. Following the AI news."
    ck = Checker("no")
    serve_ai(monkeypatch, ck, disqualifier_hit=SIGN, disqualifier_evidence="Following the AI news")
    a = run(client, text, 6)
    assert a["disqualifier_hit"] == "" and a["fit_score"] == 84 and not any("poor-fit" in n for n in a["score_notes"])
    assert len(ck.asked) == 1 and SIGN in ck.asked[0] and "Following the AI news" in ck.asked[0] and "CareerLift" not in ck.asked[0]
    ck2 = Checker("yes")
    serve_ai(monkeypatch, ck2, disqualifier_hit=SIGN, disqualifier_evidence="We do everything by hand")
    a2 = run(client, text, 7)
    assert a2["fit_score"] == 25 and any(n.startswith('Their words: "We do everything by hand') for n in a2["score_notes"])


def test_the_check_counts_as_an_ai_action_and_a_limit_means_buyer(client, env, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server")
    other = make_client("normal3@example.com")
    other.put("/api/profile", json={"business_name": "Acme", "onboarded": True, "icp": {"industries": ["dental clinics"], "roles": ["operations manager"], "company_size": "5 to 50", "regions": ["Pakistan"], "pains": [], "disqualifiers": []}})  # no own AI key: the server key pays
    ck = Checker("yes")
    serve_ai(monkeypatch, ck, prospect_type="peer", peer_evidence="I build AI automations for businesses")
    assert run(other, OMAR, 8)["prospect_type"] == "peer"
    assert other.get("/api/settings").json()["ai_actions_used"] == 2  # the analysis and the check
    monkeypatch.setattr(get_settings(), "ai_actions_per_day", 3)  # room for the analysis but not for the check
    ck.asked.clear()
    a = run(other, OMAR, 9)
    assert a["prospect_type"] == "buyer" and ck.asked == []  # the limit stopped the check, so no peer verdict


# ---- employment type is not a company ----

@pytest.mark.parametrize("raw,company,kind", [
    ("Freelancer", "", "Freelance"), ("Freelance", "", "Freelance"), ("Self-employed", "", "Self-employed"), ("Full-time", "", "Full-time"),
    ("Part-time", "", "Part-time"), ("Contract", "", "Contract"), ("Acme · Full-time", "Acme", "Full-time"), ("Acme Corp · Freelance", "Acme Corp", "Freelance"),
    ("Brightline Dental", "Brightline Dental", ""), ("Contractors United", "Contractors United", ""), ("Freelancer.com", "Freelancer.com", ""),
])
def test_split_company(raw, company, kind):
    assert apify.split_company(raw) == (company, kind)


def test_a_freelance_profile_has_no_company_and_shows_freelance(client, env, monkeypatch):
    item = {"firstName": "Maria", "lastName": "Anosova", "headline": "ProductHunt Jedi Master · Freelancer", "jobTitle": "ProductHunt Jedi Master", "companyName": "Freelancer", "summary": "Exploring the world of AI."}
    d = apify.normalize(item, "https://www.linkedin.com/in/maria")
    assert d.company_name == "" and d.employment == "Freelance"
    t = d.to_text()
    assert "Employment type: Freelance" in t and "ProductHunt Jedi Master at Freelancer" not in t
    serve(monkeypatch, FakeApify(items=[item]))
    lead = add(client, linkedin_url="https://www.linkedin.com/in/maria")
    assert lead["company_name"] == "" and lead["employment"] == "Freelance" and lead["job_title"] == "ProductHunt Jedi Master"


def test_employment_type_field_on_the_position_and_normal_companies_still_read(client, env, monkeypatch):
    d = apify.normalize({"firstName": "Sam", "positions": [{"title": "Designer", "companyName": "Pixel Co", "employmentType": "Full-time"}]}, "https://www.linkedin.com/in/sam")
    assert d.company_name == "Pixel Co" and d.employment == "Full-time"
    d2 = apify.normalize({"firstName": "Sam", "jobTitle": "Designer", "companyName": "Brightline Dental"}, "https://www.linkedin.com/in/sam")
    assert d2.company_name == "Brightline Dental" and d2.employment == ""
    assert "Designer at Brightline Dental" in d2.to_text() and "Employment type" not in d2.to_text()
