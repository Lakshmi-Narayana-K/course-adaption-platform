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


def _t(action, label, from_states, to_state, permission, *, requires_reason=False, guard=None):
    return Transition(
        action=action,
        label=label,
        from_states=frozenset(from_states),
        to_state=to_state,
        permission=permission,
        requires_reason=requires_reason,
        guard=guard,
    )


ROLLOUT_TRANSITIONS: tuple[Transition, ...] = (
    _t("start_review", "Start Review", [RS.SHARED], RS.IN_REVIEW, Permission.MANAGE_ROLLOUTS),
    _t("approve", "Approve", [RS.SHARED, RS.IN_REVIEW], RS.APPROVED,
       Permission.APPROVE_ROLLOUT, guard="no_open_requests"),
    _t("go_live", "Mark Live", [RS.APPROVED], RS.LIVE, Permission.MANAGE_ROLLOUTS),
)
ROLLOUT_REOPENABLE_STATUSES = frozenset({RS.SHARED, RS.APPROVED})


CHANGE_REQUEST_TRANSITIONS: tuple[Transition, ...] = (
    _t("send_for_review", "Send For Review", [CR.OPEN], CR.SENT_FOR_REVIEW,
       Permission.WORK_REQUEST, guard="version_attached"),
    _t("accept", "Accept", [CR.SENT_FOR_REVIEW], CR.RESOLVED, Permission.REVIEW_REQUEST),
    _t("request_changes", "Request More Changes", [CR.SENT_FOR_REVIEW], CR.OPEN,
       Permission.REVIEW_REQUEST, requires_reason=True),
    _t("reject", "Reject", [CR.OPEN], CR.REJECTED, Permission.WORK_REQUEST,
       requires_reason=True),
)
