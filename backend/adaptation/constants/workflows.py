"""Single source of truth for the rollout workflow.

CSI coordinators run the rollout end to end; the CSI Head monitors and is pulled in only
when a coordinator asks (and then the rollout waits for the Head's decision):

    Awaiting university review ──Approve──▶ Approved by university
    ──Hand over to content team──▶ With content team ──Hand back to CSI for testing──▶
    Ready for CSI testing ──(Shared beta with university)──▶ University reviewing beta
    ──Mark Live──▶ Live

    Awaiting university review ──Request Edits──▶ Edits requested by university
    Edits requested by university ──Send to university──▶ Awaiting university review
    Edits requested by university ──Ask CSI Head to approve──▶ Awaiting CSI Head approval
    Awaiting CSI Head approval ──Approve & Send──▶ Awaiting university review
    Awaiting CSI Head approval ──Request Changes──▶ Changes requested by CSI Head
    Ready for CSI testing / University reviewing beta ──Send back to content team──▶
    With content team

    University reviewing beta ──Beta looks good──▶ Beta approved by university
    University reviewing beta ──Request beta changes──▶ Beta changes requested
    Beta changes requested ──Send back to content team / Share beta again──▶ ...
    Once the beta is shared, production waits for the university's beta approval.
"""

from dataclasses import dataclass

from adaptation.constants.enums import RolloutStatus as RS
from adaptation.constants.permissions import Permission


@dataclass(frozen=True)
class Transition:
    action: str
    label: str
    from_states: frozenset[str]
    to_state: str
    permission: str
    requires_reason: bool = False
    # Not offered to actors holding this permission (the Head doesn't ask themselves).
    hidden_with: str | None = None


def _t(action, label, from_states, to_state, permission, *, requires_reason=False,
       hidden_with=None):
    return Transition(
        action=action,
        label=label,
        from_states=frozenset(from_states),
        to_state=to_state,
        permission=permission,
        requires_reason=requires_reason,
        hidden_with=hidden_with,
    )


BETA_TESTING = [RS.READY_FOR_CSI_TESTING, RS.UNIVERSITY_BETA_REVIEW,
                RS.BETA_CHANGES_REQUESTED, RS.BETA_APPROVED_BY_UNIVERSITY]

ROLLOUT_TRANSITIONS: tuple[Transition, ...] = (
    _t("approve_and_send", "Approve & Send to University", [RS.AWAITING_CSI_HEAD],
       RS.AWAITING_UNIVERSITY_REVIEW, Permission.APPROVE_OUTGOING),
    _t("request_changes", "Request Changes", [RS.AWAITING_CSI_HEAD],
       RS.CHANGES_REQUESTED_BY_CSI_HEAD, Permission.APPROVE_OUTGOING, requires_reason=True),
    _t("send_to_university", "Send to university", [RS.EDITS_REQUESTED_BY_UNIVERSITY],
       RS.AWAITING_UNIVERSITY_REVIEW, Permission.MANAGE_COURSES),
    _t("submit_to_csi_head", "Ask CSI Head to approve",
       [RS.CHANGES_REQUESTED_BY_CSI_HEAD, RS.EDITS_REQUESTED_BY_UNIVERSITY],
       RS.AWAITING_CSI_HEAD, Permission.MANAGE_COURSES,
       hidden_with=Permission.APPROVE_OUTGOING),
    _t("approve", "Approve", [RS.AWAITING_UNIVERSITY_REVIEW], RS.APPROVED_BY_UNIVERSITY,
       Permission.REVIEW_ROLLOUT),
    _t("request_edits", "Request Edits", [RS.AWAITING_UNIVERSITY_REVIEW],
       RS.EDITS_REQUESTED_BY_UNIVERSITY, Permission.REVIEW_ROLLOUT, requires_reason=True),
    _t("hand_over_to_content", "Hand over to content team", [RS.APPROVED_BY_UNIVERSITY],
       RS.WITH_CONTENT_TEAM, Permission.MANAGE_COURSES),
    _t("ready_for_testing", "Pushed to beta", [RS.WITH_CONTENT_TEAM],
       RS.READY_FOR_CSI_TESTING, Permission.PREPARE_CONTENT),
    _t("push_to_production", "Pushed to production",
       [RS.WITH_CONTENT_TEAM, RS.READY_FOR_CSI_TESTING, RS.BETA_APPROVED_BY_UNIVERSITY],
       RS.PRODUCTION_CHECK, Permission.PREPARE_CONTENT),
    _t("share_beta_with_university", "Shared beta with university",
       [RS.READY_FOR_CSI_TESTING, RS.BETA_CHANGES_REQUESTED],
       RS.UNIVERSITY_BETA_REVIEW, Permission.MANAGE_COURSES),
    _t("approve_beta", "Beta looks good", [RS.UNIVERSITY_BETA_REVIEW],
       RS.BETA_APPROVED_BY_UNIVERSITY, Permission.REVIEW_ROLLOUT),
    _t("request_beta_changes", "Request beta changes", [RS.UNIVERSITY_BETA_REVIEW],
       RS.BETA_CHANGES_REQUESTED, Permission.REVIEW_ROLLOUT, requires_reason=True),
    _t("record_beta_approval", "Record university's beta approval", [RS.UNIVERSITY_BETA_REVIEW],
       RS.BETA_APPROVED_BY_UNIVERSITY, Permission.MANAGE_COURSES, requires_reason=True),
    _t("request_content_fixes", "Send back to content team",
       [*BETA_TESTING, RS.PRODUCTION_CHECK], RS.WITH_CONTENT_TEAM, Permission.MANAGE_COURSES,
       requires_reason=True),
    _t("go_live", "Mark Live", [RS.PRODUCTION_CHECK], RS.LIVE, Permission.MANAGE_COURSES),
)
