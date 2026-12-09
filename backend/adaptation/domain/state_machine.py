from collections.abc import Callable, Iterable

from adaptation.constants.workflows import (
    CHANGE_REQUEST_TRANSITIONS,
    ROLLOUT_TRANSITIONS,
    SYSTEM_ROLE,
    Transition,
)
from adaptation.exceptions import (
    DomainError,
    InvalidTransitionError,
    PermissionDeniedError,
    TransitionGuardError,
)

GuardFn = Callable[[object, dict], None]


class StateMachine:
    """Validates transitions declared as data; side effects live in interactors."""

    def __init__(self, transitions: Iterable[Transition]) -> None:
        self._transitions = {transition.action: transition for transition in transitions}

    @property
    def transitions(self) -> tuple[Transition, ...]:
        return tuple(self._transitions.values())

    def get(self, action: str) -> Transition:
        transition = self._transitions.get(action)
        if transition is None:
            raise InvalidTransitionError(f"Unknown action '{action}'.")
        return transition

    def available(self, current_state: str, role: str) -> list[Transition]:
        return [
            transition
            for transition in self._transitions.values()
            if current_state in transition.from_states and role in transition.allowed_roles
        ]

    def validate(
        self,
        *,
        entity,
        action: str,
        role: str,
        reason: str = "",
        guards: dict[str, GuardFn] | None = None,
        context: dict | None = None,
    ) -> Transition:
        transition = self.get(action)
        if entity.status not in transition.from_states:
            raise InvalidTransitionError(
                f"Action '{action}' is not allowed from status '{entity.status}'."
            )
        if role not in transition.allowed_roles:
            if role == SYSTEM_ROLE:
                raise InvalidTransitionError(f"Action '{action}' cannot be triggered by system.")
            raise PermissionDeniedError(f"Your role cannot perform '{transition.label}'.")
        if transition.requires_reason and not (reason or "").strip():
            raise DomainError(
                f"A reason is required for '{transition.label}'.", code="reason_required"
            )
        if transition.guard:
            guard = (guards or {}).get(transition.guard)
            if guard is None:
                raise TransitionGuardError(f"Guard '{transition.guard}' is not registered.")
            guard(entity, context or {})
        return transition


rollout_state_machine = StateMachine(ROLLOUT_TRANSITIONS)
change_request_state_machine = StateMachine(CHANGE_REQUEST_TRANSITIONS)
