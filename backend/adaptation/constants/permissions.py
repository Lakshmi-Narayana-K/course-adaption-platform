"""The single role → permission table. Backend checks and frontend buttons both read it."""

from django.db import models

from adaptation.constants.enums import Role


class Permission(models.TextChoices):
    MANAGE_COURSES = "manage_courses", "Create courses, upload versions and share them"
    MANAGE_ROLLOUTS = "manage_rollouts", "Assign rollout coordinators"
    APPROVE_OUTGOING = "approve_outgoing", "Approve what is sent to universities and go live"
    APPROVE_ROLLOUT = "approve_rollout", "Approve a rollout"
    RAISE_REQUEST = "raise_request", "Raise a change request"
    WORK_REQUEST = "work_request", "Send a request for review, reject or reassign it"
    REVIEW_REQUEST = "review_request", "Accept or ask for more changes on a request"
    COMMENT_EXTERNAL = "comment_external", "Post comments"
    COMMENT_INTERNAL = "comment_internal", "Log calls, emails and meetings"
    ACT_ON_BEHALF = "act_on_behalf", "Record actions on behalf of a university"
    MANAGE_CONTACTS = "manage_contacts", "Add and edit university contacts"
    VIEW_DASHBOARD = "view_dashboard", "View the dashboard"
    VIEW_INTERNAL = "view_internal", "See every university and CSI-internal steps"


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    Role.CSI_HEAD: frozenset(Permission),
    Role.CSI_COORDINATOR: frozenset(Permission) - {Permission.APPROVE_OUTGOING},
    Role.UNIVERSITY_USER: frozenset({
        Permission.APPROVE_ROLLOUT,
        Permission.RAISE_REQUEST,
        Permission.REVIEW_REQUEST,
        Permission.COMMENT_EXTERNAL,
    }),
    Role.LEADERSHIP: frozenset({Permission.VIEW_DASHBOARD, Permission.VIEW_INTERNAL}),
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
