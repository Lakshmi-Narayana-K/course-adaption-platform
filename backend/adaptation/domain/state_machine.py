from collections.abc import Iterable

from adaptation.constants.permissions import has_permission
from adaptation.constants.workflows import ROLLOUT_TRANSITIONS, Transition
from adaptation.exceptions import DomainError, InvalidTransitionError, PermissionDeniedError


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
            if current_state in transition.from_states and self._allowed(transition, role)
        ]

    @staticmethod
    def _allowed(transition: Transition, role: str) -> bool:
        return has_permission(role, transition.permission) and not (
            transition.hidden_with and has_permission(role, transition.hidden_with)
        )

    def validate(self, *, entity, action: str, role: str, reason: str = "") -> Transition:
        transition = self.get(action)
        if entity.status not in transition.from_states:
            raise InvalidTransitionError(
                f"'{transition.label}' is not allowed while the status is "
                f"'{entity.get_status_display()}'."
            )
        if not self._allowed(transition, role):
            raise PermissionDeniedError(f"Your role cannot perform '{transition.label}'.")
        if transition.requires_reason and not (reason or "").strip():
            raise DomainError(
                f"A reason is required for '{transition.label}'.", code="reason_required"
            )
        return transition


rollout_state_machine = StateMachine(ROLLOUT_TRANSITIONS)
