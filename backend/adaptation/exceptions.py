class DomainError(Exception):
    """Base error for business-rule violations; surfaced to API clients as HTTP 400."""

    code = "domain_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class ImmutableRecordError(DomainError):
    code = "immutable_record"


class InvalidTransitionError(DomainError):
    code = "invalid_transition"


class TransitionGuardError(DomainError):
    code = "transition_guard_failed"


class PermissionDeniedError(Exception):
    """Raised when the actor's role or scope does not allow the operation (HTTP 403)."""

    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(message)
        self.message = message
