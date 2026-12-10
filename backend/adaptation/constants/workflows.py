"""Single source of truth for both workflow state machines."""

from dataclasses import dataclass

from adaptation.constants.enums import ChangeRequestStatus as CR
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
    guard: str | None = None
    # Where the action lands when the actor can approve outgoing work themselves (CSI Head);
    # everyone else lands in ``to_state`` and waits for the Head.
    approved_state: str | None = None


def _t(action, label, from_states, to_state, permission, *, requires_reason=False, guard=None,
       approved_state=None):
    return Transition(
        action=action,
        label=label,
        from_states=frozenset(from_states),
        to_state=to_state,
        permission=permission,
        requires_reason=requires_reason,
        guard=guard,
        approved_state=approved_state,
    )


ROLLOUT_TRANSITIONS: tuple[Transition, ...] = (
    _t("approve_share", "Approve & Share", [RS.PENDING_APPROVAL], RS.SHARED,
       Permission.APPROVE_OUTGOING),
    _t("send_back_share", "Send Back", [RS.PENDING_APPROVAL], RS.SENT_BACK,
       Permission.APPROVE_OUTGOING, requires_reason=True),
    _t("resubmit_share", "Resubmit For Approval", [RS.SENT_BACK], RS.PENDING_APPROVAL,
       Permission.MANAGE_COURSES, approved_state=RS.SHARED),
    _t("approve", "Approve", [RS.SHARED, RS.IN_REVIEW], RS.APPROVED,
       Permission.APPROVE_ROLLOUT, guard="no_open_requests"),
    _t("go_live", "Mark Live", [RS.APPROVED], RS.LIVE, Permission.APPROVE_OUTGOING),
)
ROLLOUT_REOPENABLE_STATUSES = frozenset({RS.SHARED, RS.APPROVED})


CHANGE_REQUEST_TRANSITIONS: tuple[Transition, ...] = (
    _t("send_for_review", "Send For Review", [CR.OPEN], CR.PENDING_APPROVAL,
       Permission.WORK_REQUEST, guard="version_attached", approved_state=CR.SENT_FOR_REVIEW),
    _t("approve_send", "Approve & Send", [CR.PENDING_APPROVAL], CR.SENT_FOR_REVIEW,
       Permission.APPROVE_OUTGOING),
    _t("accept", "Accept", [CR.SENT_FOR_REVIEW], CR.RESOLVED, Permission.REVIEW_REQUEST),
    _t("request_changes", "Request More Changes", [CR.SENT_FOR_REVIEW], CR.OPEN,
       Permission.REVIEW_REQUEST, requires_reason=True),
    _t("reject", "Reject", [CR.OPEN], CR.REJECTION_PENDING, Permission.WORK_REQUEST,
       requires_reason=True, approved_state=CR.REJECTED),
    _t("approve_rejection", "Approve Rejection", [CR.REJECTION_PENDING], CR.REJECTED,
       Permission.APPROVE_OUTGOING),
    _t("send_back", "Send Back", [CR.PENDING_APPROVAL, CR.REJECTION_PENDING], CR.OPEN,
       Permission.APPROVE_OUTGOING, requires_reason=True),
)
