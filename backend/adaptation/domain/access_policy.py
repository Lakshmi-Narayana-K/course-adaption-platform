"""Role + scope permission rules.

Every API request is resolved to an ``Actor``. What a role may do comes from
``ROLE_PERMISSIONS``; university users can never reach another university's data.
"""

from dataclasses import dataclass
from uuid import UUID

from adaptation.constants.enums import CommunicationEntryType, Role, Visibility
from adaptation.constants.permissions import ROLE_PERMISSIONS, Permission, has_permission
from adaptation.exceptions import PermissionDeniedError


@dataclass(frozen=True)
class Actor:
    user: object
    role: str
    program_id: UUID | None = None
    university_id: UUID | None = None

    @property
    def is_university_scoped(self) -> bool:
        return self.role == Role.UNIVERSITY_USER

    @property
    def permissions(self) -> list[str]:
        return sorted(ROLE_PERMISSIONS.get(self.role, frozenset()))

    def can(self, permission: str) -> bool:
        return has_permission(self.role, permission)

    @property
    def display_name(self) -> str:
        return self.user.get_full_name() or self.user.username


def build_actor(user) -> Actor:
    profile = getattr(user, "profile", None)
    if profile is None:
        raise PermissionDeniedError("Your account has no platform role assigned.")
    if profile.role == Role.UNIVERSITY_USER:
        if profile.university_id is None:
            raise PermissionDeniedError("Your account is not linked to a university.")
        if not profile.university.portal_login_enabled:
            raise PermissionDeniedError("Portal access is not enabled for your university.")
    return Actor(
        user=user,
        role=profile.role,
        program_id=profile.program_id,
        university_id=profile.university_id,
    )


def require(actor: Actor, permission: str) -> None:
    if not actor.can(permission):
        raise PermissionDeniedError(f"Your role cannot {Permission(permission).label.lower()}.")


def ensure_university_access(actor: Actor, university_id: UUID) -> None:
    if actor.is_university_scoped and actor.university_id != university_id:
        raise PermissionDeniedError("Out of scope for your university.")


def ensure_on_behalf_of_allowed(actor: Actor, on_behalf_of: str) -> None:
    if on_behalf_of:
        require(actor, Permission.ACT_ON_BEHALF)


def ensure_can_post_communication(actor: Actor, *, visibility: str, entry_type: str) -> None:
    if visibility == Visibility.EXTERNAL and entry_type == CommunicationEntryType.COMMENT:
        require(actor, Permission.COMMENT_EXTERNAL)
    else:
        require(actor, Permission.COMMENT_INTERNAL)


def can_view_internal(actor: Actor) -> bool:
    return actor.can(Permission.VIEW_INTERNAL)
