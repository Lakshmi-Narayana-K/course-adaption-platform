"""Single source of truth for the rollout workflow.

CSI Coordinator → CSI Head → University Academic Head → Content team, with every hand-back
explicit:

    Awaiting CSI Head approval ──Approve & Send──▶ Awaiting university review ──Approve──▶
    Approved by university ──Hand over to content team──▶ With content team ──Mark Live──▶ Live

    Awaiting CSI Head approval ──Request Changes──▶ Changes requested by CSI Head
    Awaiting university review ──Request Edits──▶ Edits requested by university
    (either) ──Submit to CSI Head──▶ Awaiting CSI Head approval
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
    # Where the action lands when the actor can approve outgoing work themselves (CSI Head);
    # everyone else lands in ``to_state`` and waits for the Head.
    approved_state: str | None = None


def _t(action, label, from_states, to_state, permission, *, requires_reason=False,
       approved_state=None):
    return Transition(
        action=action,
        label=label,
        from_states=frozenset(from_states),
        to_state=to_state,
        permission=permission,
        requires_reason=requires_reason,
        approved_state=approved_state,
    )


ROLLOUT_TRANSITIONS: tuple[Transition, ...] = (
    _t("approve_and_send", "Approve & Send to University", [RS.AWAITING_CSI_HEAD],
       RS.AWAITING_UNIVERSITY_REVIEW, Permission.APPROVE_OUTGOING),
    _t("request_changes", "Request Changes", [RS.AWAITING_CSI_HEAD],
       RS.CHANGES_REQUESTED_BY_CSI_HEAD, Permission.APPROVE_OUTGOING, requires_reason=True),
    _t("submit_to_csi_head", "Submit to CSI Head",
       [RS.CHANGES_REQUESTED_BY_CSI_HEAD, RS.EDITS_REQUESTED_BY_UNIVERSITY],
       RS.AWAITING_CSI_HEAD, Permission.MANAGE_COURSES,
       approved_state=RS.AWAITING_UNIVERSITY_REVIEW),
    _t("approve", "Approve", [RS.AWAITING_UNIVERSITY_REVIEW], RS.APPROVED_BY_UNIVERSITY,
       Permission.REVIEW_ROLLOUT),
    _t("request_edits", "Request Edits", [RS.AWAITING_UNIVERSITY_REVIEW],
       RS.EDITS_REQUESTED_BY_UNIVERSITY, Permission.REVIEW_ROLLOUT, requires_reason=True),
    _t("hand_over_to_content", "Hand over to content team", [RS.APPROVED_BY_UNIVERSITY],
       RS.WITH_CONTENT_TEAM, Permission.MANAGE_COURSES),
    _t("go_live", "Mark Live", [RS.WITH_CONTENT_TEAM], RS.LIVE, Permission.PUBLISH_CONTENT),
)
