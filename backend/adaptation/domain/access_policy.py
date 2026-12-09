"""Role + scope permission rules.

Every API request is resolved to an ``Actor``. Scope (program, university,
campus, team) is evaluated together with the role; university-scoped roles can
never reach another university's data.
"""

from dataclasses import dataclass
from uuid import UUID

from adaptation.constants.enums import (
    INTERNAL_ROLES,
    UNIVERSITY_SCOPED_ROLES,
    CommunicationEntryType,
    Role,
    Visibility,
)
from adaptation.exceptions import PermissionDeniedError


@dataclass(frozen=True)
class Actor:
    user: object
    role: str
    program_id: UUID | None = None
    university_id: UUID | None = None
    campus_id: UUID | None = None
    team_id: UUID | None = None

    @property
    def is_csi(self) -> bool:
        return self.role == Role.CSI_COORDINATOR

    @property
    def is_internal(self) -> bool:
        return self.role in INTERNAL_ROLES

    @property
    def is_university_scoped(self) -> bool:
        return self.role in UNIVERSITY_SCOPED_ROLES

    @property
    def is_read_only(self) -> bool:
        return self.role == Role.LEADERSHIP

    @property
    def display_name(self) -> str:
        full_name = self.user.get_full_name()
        return full_name or self.user.username


def build_actor(user) -> Actor:
    profile = getattr(user, "profile", None)
    if profile is None:
        raise PermissionDeniedError("Your account has no platform role assigned.")
    if profile.role in UNIVERSITY_SCOPED_ROLES and profile.university_id is None:
        raise PermissionDeniedError("Your account is not linked to a university.")
    if profile.role == Role.UNIVERSITY_USER and not profile.university.portal_login_enabled:
        raise PermissionDeniedError("Portal access is not enabled for your university.")
    return Actor(
        user=user,
        role=profile.role,
        program_id=profile.program_id,
        university_id=profile.university_id,
        campus_id=profile.campus_id,
        team_id=profile.team_id,
    )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PermissionDeniedError(message)


def can_access_university(actor: Actor, university_id: UUID) -> bool:
    if actor.is_university_scoped:
        return actor.university_id == university_id
    return True


def ensure_university_access(actor: Actor, university_id: UUID) -> None:
    _require(can_access_university(actor, university_id), "Out of scope for your university.")


def ensure_can_manage_courses(actor: Actor) -> None:
    _require(actor.role in {Role.CSI_COORDINATOR, Role.CONTENT},
             "Only CSI or Content can manage courses.")


def ensure_can_coordinate(actor: Actor) -> None:
    _require(actor.is_csi, "Only the CSI & Infra coordinator can perform this action.")


def ensure_can_create_change_request(actor: Actor) -> None:
    _require(actor.role in {Role.CSI_COORDINATOR, Role.UNIVERSITY_USER},
             "Only CSI or university users can log change requests.")


def ensure_can_record_approval(actor: Actor) -> None:
    _require(actor.role in {Role.CSI_COORDINATOR, Role.UNIVERSITY_USER},
             "Only CSI or university users can record approvals.")


def ensure_can_upload_adapted_version(actor: Actor) -> None:
    _require(actor.role in {Role.CSI_COORDINATOR, Role.CONTENT},
             "Only CSI or Content can attach adapted versions.")


def ensure_can_submit_validation(actor: Actor) -> None:
    _require(actor.role in {Role.INSTRUCTOR_VALIDATOR, Role.CSI_COORDINATOR},
             "Only instructor validators or CSI can submit validation feedback.")


def ensure_on_behalf_of_allowed(actor: Actor, on_behalf_of: str) -> None:
    if on_behalf_of and not actor.is_csi:
        raise PermissionDeniedError("Only CSI can record actions on behalf of others.")


def ensure_can_post_communication(actor: Actor, *, visibility: str, entry_type: str) -> None:
    _require(not actor.is_read_only, "Leadership has read-only access.")
    if actor.role == Role.UNIVERSITY_USER:
        _require(
            visibility == Visibility.EXTERNAL and entry_type == CommunicationEntryType.COMMENT,
            "University users can only post university-visible comments.",
        )
        return
    if visibility == Visibility.EXTERNAL:
        _require(actor.is_csi, "Only CSI can post university-visible messages.")
    if entry_type == CommunicationEntryType.INTERACTION_LOG:
        _require(
            actor.role in {Role.CSI_COORDINATOR, Role.CONTENT, Role.TEAM_MEMBER},
            "Only internal teams can log offline interactions.",
        )


def can_view_internal_communications(actor: Actor) -> bool:
    return actor.role != Role.UNIVERSITY_USER
