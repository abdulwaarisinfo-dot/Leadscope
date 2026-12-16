from datetime import timedelta

import pytest

from app.models import Lead, utcnow
from app.services import pipeline
from app.services.settings_store import EffectiveConfig

CFG = EffectiveConfig("", "", "", "", [3, 5, 7], 7, 7)


def make_lead(**kw) -> Lead:
    base = dict(
        created_at=utcnow(),
        analysis_status="done",
        analysis={"first_message": {"subject": "S", "body": "B"}, "linkedin_invite_note": "Hi", "follow_ups": [{"body": "f1"}, {"body": "f2"}, {"body": "f3"}]},
        followups_sent=0,
    )
    base.update(kw)
    lead = Lead(**base)
    pipeline.refresh(lead, CFG)
    return lead


def test_new_lead_without_analysis_has_no_action():
    lead = make_lead(analysis_status="running", analysis=None)
    assert (lead.stage, lead.next_action) == ("new", None)


def test_ready_lead_starts_outreach_and_path_depends_on_email():
    assert make_lead(email="a@b.co").next_action == "start_outreach"
    with_email = [b.action for b in pipeline.buttons_for(make_lead(email="a@b.co"))]
    without = [b.action for b in pipeline.buttons_for(make_lead())]
    assert with_email == ["email_sent", "invite_sent"]
    assert without == ["invite_sent"]


def test_linkedin_only_path_runs_in_order():
    lead = make_lead()
    pipeline.apply_action(lead, "invite_sent", CFG)
    assert (lead.stage, lead.next_action) == ("invite_sent", "check_acceptance")
    assert lead.next_action_at - lead.invite_sent_at == timedelta(days=7)

    pipeline.apply_action(lead, "accepted", CFG)
    assert (lead.stage, lead.next_action) == ("connected", "send_message")

    pipeline.apply_action(lead, "message_sent", CFG)
    assert (lead.stage, lead.next_action) == ("contacted", "follow_up")
    assert lead.next_action_at - lead.last_touch_at == timedelta(days=3)

    for gap in (5, 7):
        pipeline.apply_action(lead, "follow_up_sent", CFG)
        assert lead.next_action == "follow_up"
        assert lead.next_action_at - lead.last_touch_at == timedelta(days=gap)
    pipeline.apply_action(lead, "follow_up_sent", CFG)
    assert lead.followups_sent == 3 and lead.next_action == "close_out"


def test_email_path_then_late_acceptance_asks_for_linkedin_message():
    lead = make_lead(email="a@b.co")
    pipeline.apply_action(lead, "email_sent", CFG)
    pipeline.apply_action(lead, "invite_sent", CFG)
    assert (lead.stage, lead.next_action) == ("contacted", "follow_up")
    pipeline.apply_action(lead, "accepted", CFG)
    assert lead.next_action == "send_message"
    pipeline.apply_action(lead, "message_sent", CFG)
    assert lead.next_action == "follow_up"


def test_drafts_follow_the_next_action():
    lead = make_lead(email="a@b.co")
    assert [d.key for d in pipeline.drafts_for(lead)] == ["email", "invite"]
    pipeline.apply_action(lead, "email_sent", CFG)
    d = pipeline.drafts_for(lead)
    assert [x.key for x in d] == ["follow_up_1"] and d[0].body == "f1"


def test_terminal_states_block_actions_until_reopened():
    lead = make_lead()
    pipeline.apply_action(lead, "lost", CFG)
    assert (lead.stage, lead.next_action) == ("lost", None)
    with pytest.raises(ValueError):
        pipeline.apply_action(lead, "invite_sent", CFG)
    pipeline.apply_action(lead, "reopen", CFG)
    assert lead.stage == "ready"


def test_snooze_pushes_due_date_and_clears_on_next_action():
    lead = make_lead()
    pipeline.apply_action(lead, "invite_sent", CFG)
    pipeline.apply_action(lead, "snooze", CFG, days=10)
    assert lead.next_action_at - utcnow() > timedelta(days=9)
    pipeline.apply_action(lead, "accepted", CFG)
    assert lead.snoozed_until is None


def test_invalid_moves_are_rejected():
    lead = make_lead()
    with pytest.raises(ValueError):
        pipeline.apply_action(lead, "follow_up_sent", CFG)
    pipeline.apply_action(lead, "invite_sent", CFG)
    with pytest.raises(ValueError):
        pipeline.apply_action(lead, "invite_sent", CFG)


def test_website_from_text_skips_job_boards_and_socials():
    from app.services.analysis import website_from_text

    text = "CTO at Acme\nApply: https://job-boards.greenhouse.io/other/jobs/123\nhttps://www.linkedin.com/in/x\nhttps://facebook.com/acme\nSite: https://acme.example/about"
    assert website_from_text(text) == "https://acme.example/about" or website_from_text(text).startswith("https://acme.example")
    assert website_from_text("https://boards.greenhouse.io/x/jobs/1") == ""


# ---------- fit scoring ----------

from app.services import scoring  # noqa: E402

ICP_FULL = {"industries": ["dental clinics"], "roles": ["owner", "operations manager"], "company_size": "5 to 50", "regions": ["Pakistan"], "pains": [], "disqualifiers": ["solo practitioner with no staff"]}


def card(**levels):
    base = {k: "unknown" for k in scoring.WEIGHTS}
    base.update(levels)
    return [{"key": k, "level": v, "note": f"{k} note"} for k, v in base.items()]


def test_all_strong_scores_100_and_is_strong():
    r = scoring.compute(card(**{k: "strong" for k in scoring.WEIGHTS}), ICP_FULL)
    assert r["score"] == 100 and r["label"] == "strong" and r["confidence"] == "high"


def test_no_evidence_of_need_caps_the_score_below_strong():
    r = scoring.compute(card(industry="strong", role="strong", size="strong", region="strong", need="unknown", timing="strong"), ICP_FULL)
    assert r["score"] == 64 and r["label"] == "possible"
    assert any("evidence" in n for n in r["notes"])


def test_wrong_person_and_disqualifier_caps():
    r = scoring.compute(card(industry="strong", role="weak", need="strong", size="strong", region="strong", timing="strong"), ICP_FULL)
    assert r["score"] == 59
    r2 = scoring.compute(card(**{k: "strong" for k in scoring.WEIGHTS}), ICP_FULL, "Solo practitioner with no staff")
    assert r2["score"] == 25 and r2["label"] == "weak"
    # a made-up disqualifier that is not in the user's list is ignored
    r3 = scoring.compute(card(**{k: "strong" for k in scoring.WEIGHTS}), ICP_FULL, "seems boring")
    assert r3["score"] == 100


def test_only_defined_icp_criteria_count_and_unknowns_lower_confidence():
    r = scoring.compute(card(need="strong", timing="strong"), {"industries": [], "roles": [], "company_size": "", "regions": [], "disqualifiers": []})
    assert [row["key"] for row in r["rows"]] == ["need", "timing"] and r["score"] == 100
    low = scoring.compute(card(), ICP_FULL)
    assert low["confidence"] == "low" and low["score"] <= 35 + 1
    assert scoring.compute([], ICP_FULL) is None
