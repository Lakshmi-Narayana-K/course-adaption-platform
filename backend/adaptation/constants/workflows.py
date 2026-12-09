"""Single source of truth for both workflow state machines.

Adding a state or an approval step should only require editing this module
(plus a guard in the interactor layer if the step has a precondition).
"""

from dataclasses import dataclass

from adaptation.constants.enums import ChangeRequestStatus as CR
from adaptation.constants.enums import Role
from adaptation.constants.enums import RolloutStatus as RS

SYSTEM_ROLE = "system"


@dataclass(frozen=True)
class Transition:
    action: str
    label: str
    from_states: frozenset[str]
    to_state: str
    allowed_roles: frozenset[str]
    requires_reason: bool = False
    guard: str | None = None


def _t(action, label, from_states, to_state, roles, *, requires_reason=False, guard=None):
    return Transition(
        action=action,
        label=label,
        from_states=frozenset(from_states),
        to_state=to_state,
        allowed_roles=frozenset(roles),
        requires_reason=requires_reason,
        guard=guard,
    )


CSI = Role.CSI_COORDINATOR
CONTENT = Role.CONTENT
UNIVERSITY = Role.UNIVERSITY_USER
INSTRUCTOR = Role.INSTRUCTOR_VALIDATOR


ROLLOUT_TRANSITIONS: tuple[Transition, ...] = (
    _t(
        "adopt_as_is",
        "Adopt As-Is",
        [RS.BASE_SHARED],
        RS.ADOPTED_AS_IS,
        [CSI, UNIVERSITY],
    ),
    _t(
        "start_review",
        "Start Review",
        [RS.BASE_SHARED, RS.ADOPTED_AS_IS, RS.UNIVERSITY_APPROVED, RS.CHANGES_NEEDED],
        RS.IN_REVIEW,
        [SYSTEM_ROLE],
    ),
    _t(
        "approve",
        "Record University Sign-off",
        [RS.IN_REVIEW],
        RS.UNIVERSITY_APPROVED,
        [CSI, UNIVERSITY],
        guard="university_signoff_ready",
    ),
    _t(
        "send_to_validation",
        "Send To Instructor Validation",
        [RS.ADOPTED_AS_IS, RS.UNIVERSITY_APPROVED],
        RS.INSTRUCTOR_VALIDATION,
        [CSI],
    ),
    _t(
        "skip_validation",
        "Skip Instructor Validation",
        [RS.ADOPTED_AS_IS],
        RS.VALIDATED,
        [CSI],
        requires_reason=True,
    ),
    _t(
        "validator_approve",
        "Validation Approved",
        [RS.INSTRUCTOR_VALIDATION],
        RS.VALIDATED,
        [INSTRUCTOR, CSI],
        guard="validation_feedback_submitted",
    ),
    _t(
        "validator_changes_needed",
        "Validation: Changes Needed",
        [RS.INSTRUCTOR_VALIDATION],
        RS.CHANGES_NEEDED,
        [INSTRUCTOR, CSI],
        guard="validation_feedback_submitted",
    ),
    _t(
        "validator_conflict",
        "Validation Conflicts With Approval",
        [RS.INSTRUCTOR_VALIDATION],
        RS.CONFLICT_REVIEW,
        [INSTRUCTOR, CSI],
        guard="validation_feedback_submitted",
    ),
    _t(
        "conflict_requires_change",
        "Conflict Outcome: Change Syllabus (Re-approval Required)",
        [RS.CONFLICT_REVIEW],
        RS.IN_REVIEW,
        [CSI],
        requires_reason=True,
    ),
    _t(
        "conflict_keep_approved",
        "Conflict Outcome: Keep Approved Version",
        [RS.CONFLICT_REVIEW],
        RS.INSTRUCTOR_VALIDATION,
        [CSI],
        requires_reason=True,
    ),
    _t(
        "route_to_review",
        "Route Syllabus Change (Re-approval Required)",
        [RS.CHANGES_NEEDED],
        RS.IN_REVIEW,
        [CSI],
    ),
    _t(
        "non_syllabus_fix",
        "Non-Syllabus Fix Done (Re-validate)",
        [RS.CHANGES_NEEDED],
        RS.INSTRUCTOR_VALIDATION,
        [CSI],
        requires_reason=True,
    ),
    _t(
        "close",
        "Close Rollout",
        [RS.VALIDATED],
        RS.CLOSED,
        [CSI],
        guard="completion_checklist_complete",
    ),
)


CHANGE_REQUEST_TRANSITIONS: tuple[Transition, ...] = (
    _t("route_to_content", "Route To Content", [CR.LOGGED], CR.WITH_CONTENT, [CSI]),
    _t(
        "mark_version_ready",
        "Mark Updated Version Ready",
        [CR.WITH_CONTENT],
        CR.UPDATED_VERSION_READY,
        [CONTENT, CSI],
        guard="resolved_version_attached",
    ),
    _t(
        "send_to_university",
        "Send To University",
        [CR.UPDATED_VERSION_READY],
        CR.SENT_TO_UNIVERSITY,
        [CSI],
    ),
    _t(
        "return_to_content",
        "Return To Content",
        [CR.UPDATED_VERSION_READY],
        CR.WITH_CONTENT,
        [CSI],
        requires_reason=True,
    ),
    _t("resolve", "Mark Resolved (University Accepted)", [CR.SENT_TO_UNIVERSITY], CR.RESOLVED,
       [CSI, UNIVERSITY]),
    _t(
        "request_more_changes",
        "Request More Changes",
        [CR.SENT_TO_UNIVERSITY],
        CR.WITH_CONTENT,
        [CSI, UNIVERSITY],
        requires_reason=True,
    ),
    _t(
        "decline",
        "Decline",
        [CR.LOGGED, CR.WITH_CONTENT],
        CR.DECLINED,
        [CSI, CONTENT],
        requires_reason=True,
    ),
    _t(
        "withdraw",
        "Withdraw",
        [CR.LOGGED, CR.WITH_CONTENT, CR.ON_HOLD],
        CR.WITHDRAWN,
        [CSI, UNIVERSITY],
        requires_reason=True,
    ),
    _t(
        "hold",
        "Put On Hold",
        [CR.LOGGED, CR.WITH_CONTENT],
        CR.ON_HOLD,
        [CSI],
        requires_reason=True,
    ),
    _t("resume", "Resume", [CR.ON_HOLD], CR.WITH_CONTENT, [CSI]),
)
