"""Single source of truth for the rollout workflow.

CSI coordinators run the rollout end to end; the CSI Head monitors and is pulled in only
when a coordinator asks (optional acknowledgement):

    (Preparing for university) ──Send to university──▶ Awaiting university review
    ──Approve──▶ Approved by university  [university's role ends here]
    ──Hand over to content team──▶ With content team (learning.ccbp + Prod Sequence)
    ──Submit Prod Sequence──▶ CSI sequence & slot review
    ──Hand over to Program Ops──▶ With Program Ops (TeachOS)
    ──Mark loaded in TeachOS (Live)──▶ Live

    Awaiting university review ──Request Edits (rare)──▶ Edits requested by university
    Edits requested by university ──Send to university──▶ Awaiting university review
    Preparing / Edits requested ──Ask CSI Head to approve──▶ Awaiting CSI Head approval
    Awaiting CSI Head approval ──Approve & Send──▶ Awaiting university review
    Awaiting CSI Head approval ──Request Changes──▶ Changes requested by CSI Head
    CSI sequence & slot review ──Send back to content team──▶ With content team
    With Program Ops ──Return to CSI──▶ CSI sequence & slot review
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


ROLLOUT_TRANSITIONS: tuple[Transition, ...] = (
    _t("accept_adaptation_request", "Accept adaptation request", [RS.ADAPTATION_REQUESTED],
       RS.PREPARING_FOR_UNIVERSITY, Permission.MANAGE_COURSES),
    _t("approve_and_send", "Approve & Send to University", [RS.AWAITING_CSI_HEAD],
       RS.AWAITING_UNIVERSITY_REVIEW, Permission.APPROVE_OUTGOING),
    _t("request_changes", "Request Changes", [RS.AWAITING_CSI_HEAD],
       RS.CHANGES_REQUESTED_BY_CSI_HEAD, Permission.APPROVE_OUTGOING, requires_reason=True),
    _t("send_to_university", "Send to university",
       [RS.PREPARING_FOR_UNIVERSITY, RS.EDITS_REQUESTED_BY_UNIVERSITY],
       RS.AWAITING_UNIVERSITY_REVIEW, Permission.MANAGE_COURSES),
    _t("submit_to_csi_head", "Ask CSI Head to approve",
       [RS.PREPARING_FOR_UNIVERSITY, RS.CHANGES_REQUESTED_BY_CSI_HEAD,
        RS.EDITS_REQUESTED_BY_UNIVERSITY],
       RS.AWAITING_CSI_HEAD, Permission.MANAGE_COURSES,
       hidden_with=Permission.APPROVE_OUTGOING),
    _t("approve", "Approve", [RS.AWAITING_UNIVERSITY_REVIEW], RS.APPROVED_BY_UNIVERSITY,
       Permission.REVIEW_ROLLOUT),
    _t("request_edits", "Request Edits", [RS.AWAITING_UNIVERSITY_REVIEW],
       RS.EDITS_REQUESTED_BY_UNIVERSITY, Permission.REVIEW_ROLLOUT, requires_reason=True),
    _t("hand_over_to_content", "Hand over to content team", [RS.APPROVED_BY_UNIVERSITY],
       RS.WITH_CONTENT_TEAM, Permission.MANAGE_COURSES),
    _t("submit_prod_sequence", "Submit Prod Sequence to CSI", [RS.WITH_CONTENT_TEAM],
       RS.CSI_SEQUENCE_REVIEW, Permission.PREPARE_CONTENT),
    _t("request_content_fixes", "Send back to content team", [RS.CSI_SEQUENCE_REVIEW],
       RS.WITH_CONTENT_TEAM, Permission.MANAGE_COURSES, requires_reason=True),
    _t("hand_over_to_program_ops", "Hand over to Program Ops", [RS.CSI_SEQUENCE_REVIEW],
       RS.WITH_PROGRAM_OPS, Permission.MANAGE_COURSES),
    _t("return_to_csi", "Return to CSI", [RS.WITH_PROGRAM_OPS],
       RS.CSI_SEQUENCE_REVIEW, Permission.LOAD_TEACHOS, requires_reason=True),
    _t("mark_loaded_in_teachos", "Mark loaded in TeachOS (Live)", [RS.WITH_PROGRAM_OPS],
       RS.LIVE, Permission.LOAD_TEACHOS),
)
