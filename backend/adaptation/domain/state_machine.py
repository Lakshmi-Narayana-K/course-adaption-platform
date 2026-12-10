from collections.abc import Callable, Iterable

from adaptation.constants.permissions import Permission, has_permission
from adaptation.constants.workflows import (
    CHANGE_REQUEST_TRANSITIONS,
    ROLLOUT_TRANSITIONS,
    Transition,
)
from adaptation.exceptions import (
    DomainError,
    InvalidTransitionError,
    PermissionDeniedError,
    TransitionGuardError,
)

GuardFn = Callable[[object], None]


class StateMachine:
    """Validates transitions declared as data; side effects live in interactors."""

    def __init__(self, transitions: Iterable[Transition]) -> None:
        self._transitions = {transition.action: transition for transition in transitions}

    def get(self, action: str) -> Transition:
        transition = self._transitions.get(action)
        if transition is None:
            raise InvalidTransitionError(f"Unknown action '{action}'.")
        return transition

    def available(self, current_state: str, role: str) -> list[Transition]:
        return [
            transition
            for transition in self._transitions.values()
            if current_state in transition.from_states
            and has_permission(role, transition.permission)
        ]

    def target(self, transition: Transition, role: str) -> str:
        """The state an action lands in for this role (CSI Head skips their own approval)."""
        if transition.approved_state and has_permission(role, Permission.APPROVE_OUTGOING):
            return transition.approved_state
        return transition.to_state

    def validate(
        self,
        *,
        entity,
        action: str,
        role: str,
        reason: str = "",
        guards: dict[str, GuardFn] | None = None,
    ) -> Transition:
        transition = self.get(action)
        if entity.status not in transition.from_states:
            raise InvalidTransitionError(
                f"'{transition.label}' is not allowed while the status is "
                f"'{entity.get_status_display()}'."
            )
        if not has_permission(role, transition.permission):
            raise PermissionDeniedError(f"Your role cannot perform '{transition.label}'.")
        if transition.requires_reason and not (reason or "").strip():
            raise DomainError(
                f"A reason is required for '{transition.label}'.", code="reason_required"
            )
        if transition.guard:
            guard = (guards or {}).get(transition.guard)
            if guard is None:
                raise TransitionGuardError(f"Guard '{transition.guard}' is not registered.")
            guard(entity)
        return transition


rollout_state_machine = StateMachine(ROLLOUT_TRANSITIONS)
change_request_state_machine = StateMachine(CHANGE_REQUEST_TRANSITIONS)
