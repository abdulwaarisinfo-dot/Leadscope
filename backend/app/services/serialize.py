from ..models import Lead
from ..schemas import LeadDetail, LeadOut
from . import pipeline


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


def lead_detail(lead: Lead) -> LeadDetail:
    base = LeadDetail.model_validate(lead)
    return base.model_copy(
        update={
            "contact_path": pipeline.contact_path(lead),
            "next_action_label": pipeline.action_label(lead),
            "buttons": pipeline.buttons_for(lead),
            "more_actions": pipeline.more_actions_for(lead),
            "drafts": pipeline.drafts_for(lead),
        }
    )
