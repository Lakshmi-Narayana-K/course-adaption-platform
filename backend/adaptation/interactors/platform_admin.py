"""Platform Admin: archive test data and adjust portal user roles."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import Role  # used in set_university_default_coordinator
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.constants.enums import AuditEntityType
from adaptation.exceptions import DomainError
from adaptation.models import Course, CourseRollout, University, UserProfile

User = get_user_model()
ASSIGNABLE_ROLES = frozenset({
    Role.CSI_ADMIN, Role.CSI_MEMBER, Role.UNIVERSITY_ADMIN, Role.UNIVERSITY_MEMBER,
    Role.PLATFORM_ADMIN, Role.CONTENT_TEAM, Role.PROGRAM_OPS, Role.INSTRUCTOR_OPS,
})


@transaction.atomic
def archive_course(actor: Actor, course: Course) -> Course:
    policy.require(actor, Permission.MANAGE_PLATFORM)
    if course.archived_at is not None:
        return course
    now = timezone.now()
    course.archived_at = now
    course.save(update_fields=["archived_at", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.COURSE,
        actor_user=actor.user,
        event_type="course_archived",
        course=course,
        after={"code": course.code},
    )
    CourseRollout.objects.filter(course=course, archived_at__isnull=True).update(archived_at=now)
    return course


@transaction.atomic
def archive_rollout(actor: Actor, rollout: CourseRollout) -> CourseRollout:
    policy.require(actor, Permission.MANAGE_PLATFORM)
    if rollout.archived_at is not None:
        return rollout
    rollout.archived_at = timezone.now()
    rollout.save(update_fields=["archived_at", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="rollout_archived",
        rollout=rollout,
        after={"course": rollout.course.code, "university": rollout.university.code},
    )
    return rollout


@transaction.atomic
def archive_course_by_code(actor: Actor, *, program_id, code: str) -> Course:
    policy.require(actor, Permission.MANAGE_PLATFORM)
    normalized = "".join(code.split()).upper()
    course = Course.objects.filter(
        program_id=program_id, code=normalized, archived_at__isnull=True,
    ).first()
    if course is None:
        raise DomainError(f"No active course found with code {normalized}.", code="not_found")
    return archive_course(actor, course)


@transaction.atomic
def set_university_default_coordinator(
    actor: Actor, university: University, *, coordinator_id,
) -> University:
    policy.require(actor, Permission.MANAGE_PLATFORM)
    from django.contrib.auth import get_user_model

    User = get_user_model()
    coordinator = User.objects.filter(
        pk=coordinator_id, is_active=True, profile__role__in=(Role.CSI_ADMIN, Role.CSI_MEMBER),
    ).first()
    if coordinator is None:
        raise DomainError("Choose an active CSI coordinator.", code="invalid_coordinator")
    university.default_coordinator = coordinator
    university.save(update_fields=["default_coordinator", "updated_at"])
    return university


def list_portal_users(actor: Actor):
    policy.require(actor, Permission.MANAGE_PLATFORM)
    return (
        User.objects.filter(is_active=True, profile__isnull=False)
        .select_related("profile", "profile__university", "profile__program")
        .order_by("username")
    )


@transaction.atomic
def update_portal_user_role(actor: Actor, user: User, *, role: str) -> User:
    policy.require(actor, Permission.MANAGE_PLATFORM)
    if role not in ASSIGNABLE_ROLES:
        raise DomainError("That role cannot be assigned from the portal.", code="invalid_role")
    if user.pk == actor.user.pk:
        raise DomainError("You cannot change your own role.", code="self_role_change")
    profile: UserProfile = user.profile
    profile.role = role
    profile.save(update_fields=["role"])
    return user