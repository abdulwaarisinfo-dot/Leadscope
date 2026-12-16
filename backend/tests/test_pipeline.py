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
