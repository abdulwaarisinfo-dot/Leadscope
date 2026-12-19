from ..models import Lead
from ..schemas import FullProfile, LeadDetail, LeadOut
from . import apify, pipeline


def lead_out(lead: Lead) -> LeadOut:
    base = LeadOut.model_validate(lead)
    return base.model_copy(
        update={
            "contact_path": pipeline.contact_path(lead),
            "next_action_label": pipeline.action_label(lead),
            "buttons": pipeline.buttons_for(lead),
            "more_actions": pipeline.more_actions_for(lead),
            "drafts": pipeline.drafts_for(lead),
        }
    )


def _with_full(base: LeadDetail, lead: Lead) -> LeadDetail:
    """A lead read before the full copy existed still has the Actor's row in profile_data.raw. Build the copy from it for this
    response only: nothing is written to the lead and Apify is not called."""
    stored = lead.profile_data
    if base.profile_data is None or base.profile_data.full is not None or not isinstance(stored, dict) or not isinstance(stored.get("raw"), dict):
        return base
    full = apify.build_full_profile(stored["raw"])
    if full is None:
        return base
    return base.model_copy(update={"profile_data": base.profile_data.model_copy(update={"full": FullProfile.model_validate(full)})})


def lead_detail(lead: Lead) -> LeadDetail:
    base = _with_full(LeadDetail.model_validate(lead), lead)
    return base.model_copy(
        update={
            "contact_path": pipeline.contact_path(lead),
            "next_action_label": pipeline.action_label(lead),
            "buttons": pipeline.buttons_for(lead),
            "more_actions": pipeline.more_actions_for(lead),
            "drafts": pipeline.drafts_for(lead),
        }
    )
