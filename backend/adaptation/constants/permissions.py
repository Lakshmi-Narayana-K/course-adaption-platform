"""The single role → permission table. Backend checks and frontend buttons both read it."""

from django.db import models

from adaptation.constants.enums import Role


class Permission(models.TextChoices):
    MANAGE_COURSES = "manage_courses", "Create courses, upload versions and raise them for approval"
    MANAGE_ROLLOUTS = "manage_rollouts", "Assign rollout coordinators"
    APPROVE_OUTGOING = "approve_outgoing", "Approve what goes to universities"
    REVIEW_ROLLOUT = "review_rollout", "Approve a course or request edits"
    COMMENT = "comment", "Post comments"
    LOG_INTERACTION = "log_interaction", "Log calls, emails and meetings"
    ACT_ON_BEHALF = "act_on_behalf", "Record actions on behalf of a university"
    MANAGE_CONTACTS = "manage_contacts", "Add and edit university contacts"
    VIEW_DASHBOARD = "view_dashboard", "View the dashboard"
    VIEW_INTERNAL = "view_internal", "See every university and CSI-internal steps"
    PREPARE_CONTENT = "prepare_content", "Prepare course content and submit the Prod Sequence"
    LOAD_TEACHOS = "load_teachos", "Load the Prod Sequence into TeachOS and mark Live"


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    Role.CSI_ADMIN: frozenset(Permission) - {
        Permission.REVIEW_ROLLOUT, Permission.PREPARE_CONTENT, Permission.LOAD_TEACHOS,
    },
    Role.CSI_MEMBER: frozenset(Permission) - {
        Permission.APPROVE_OUTGOING, Permission.REVIEW_ROLLOUT,
        Permission.PREPARE_CONTENT, Permission.LOAD_TEACHOS,
    },
    Role.UNIVERSITY_ADMIN: frozenset({Permission.REVIEW_ROLLOUT, Permission.COMMENT}),
    Role.UNIVERSITY_MEMBER: frozenset({Permission.COMMENT}),
    Role.PLATFORM_ADMIN: frozenset({Permission.VIEW_DASHBOARD, Permission.VIEW_INTERNAL}),
    Role.CONTENT_TEAM: frozenset({
        Permission.PREPARE_CONTENT, Permission.COMMENT, Permission.VIEW_INTERNAL,
    }),
    Role.PROGRAM_OPS: frozenset({
        Permission.LOAD_TEACHOS, Permission.COMMENT, Permission.VIEW_INTERNAL,
    }),
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
