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
    REQUEST_ADAPTATION = "request_adaptation", "Request NIAT course adaptation for your university"
    MANAGE_UNIVERSITY_REQUIREMENTS = "manage_university_requirements", "Record standing university requirements"
    RECORD_DEVIATIONS = "record_deviations", "Record BOS deviations from the NIAT base"
    VIEW_DELIVERY = "view_delivery", "Track live course delivery for assigned universities"
    LOG_DELIVERY_FEEDBACK = "log_delivery_feedback", "Report delivery issues and Zoho tickets"
    MANAGE_PLATFORM = "manage_platform", "Archive test data and manage portal users"
    MANAGE_CALENDARS = "manage_calendars", "Create and edit semester teaching calendars"
    MANAGE_BATCHES = "manage_batches", "Create and manage intake batches and curriculum maps"


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    Role.CSI_ADMIN: frozenset(Permission) - {
        Permission.REVIEW_ROLLOUT, Permission.PREPARE_CONTENT, Permission.LOAD_TEACHOS,
        Permission.REQUEST_ADAPTATION, Permission.MANAGE_UNIVERSITY_REQUIREMENTS,
    } | {Permission.RECORD_DEVIATIONS, Permission.VIEW_DELIVERY, Permission.LOG_DELIVERY_FEEDBACK},
    Role.CSI_MEMBER: frozenset(Permission) - {
        Permission.APPROVE_OUTGOING, Permission.REVIEW_ROLLOUT,
        Permission.PREPARE_CONTENT, Permission.LOAD_TEACHOS,
        Permission.REQUEST_ADAPTATION, Permission.MANAGE_UNIVERSITY_REQUIREMENTS,
        Permission.MANAGE_BATCHES, Permission.MANAGE_PLATFORM,
    } | {Permission.RECORD_DEVIATIONS, Permission.VIEW_DELIVERY, Permission.LOG_DELIVERY_FEEDBACK},
    Role.UNIVERSITY_ADMIN: frozenset({
        Permission.REVIEW_ROLLOUT,
        Permission.COMMENT,
        Permission.REQUEST_ADAPTATION,
        Permission.MANAGE_UNIVERSITY_REQUIREMENTS,
    }),
    Role.UNIVERSITY_MEMBER: frozenset({Permission.COMMENT}),
    Role.PLATFORM_ADMIN: frozenset({
        Permission.VIEW_DASHBOARD, Permission.VIEW_INTERNAL, Permission.MANAGE_PLATFORM,
        Permission.MANAGE_CALENDARS, Permission.MANAGE_BATCHES,
    }),
    Role.CONTENT_TEAM: frozenset({
        Permission.PREPARE_CONTENT, Permission.COMMENT, Permission.VIEW_INTERNAL,
    }),
    Role.PROGRAM_OPS: frozenset({
        Permission.LOAD_TEACHOS, Permission.COMMENT, Permission.VIEW_INTERNAL,
    }),
    Role.INSTRUCTOR_OPS: frozenset({
        Permission.VIEW_DELIVERY, Permission.LOG_DELIVERY_FEEDBACK, Permission.COMMENT,
    }),
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
