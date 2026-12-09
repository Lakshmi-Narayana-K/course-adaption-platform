"""Response shapes. Views pass ``actor`` and ``request`` in the serializer context."""

from rest_framework import serializers

from adaptation.domain.access_policy import can_view_internal_communications
from adaptation.domain.state_machine import change_request_state_machine, rollout_state_machine
from adaptation.interactors.common import sla_snapshot
from adaptation.interactors.rollouts import (
    completion_blockers,
    has_bos_for_active_version,
    has_signoff_for_active_version,
    open_change_request_count,
)
from adaptation.interactors.slots import fit_status
from adaptation.models import (
    Approval,
    Campus,
    ChangeRequest,
    CommunicationEntry,
    Course,
    CourseRollout,
    CourseVersion,
    NotificationLog,
    Program,
    SlotInfo,
    Team,
    Term,
    University,
    UniversityContact,
    ValidationFeedback,
)
from adaptation.storages.artifact_storage import ArtifactStorageService

FORM_ONLY_GUARDS = {"validation_feedback_submitted"}


def user_brief(user) -> dict | None:
    if user is None:
        return None
    profile = getattr(user, "profile", None)
    return {
        "id": user.pk,
        "username": user.username,
        "full_name": user.get_full_name() or user.username,
        "email": user.email,
        "role": profile.role if profile else None,
    }


def _available_actions(machine, status: str, actor) -> list[dict]:
    if actor is None:
        return []
    return [
        {
            "action": transition.action,
            "label": transition.label,
            "to_state": transition.to_state,
            "requires_reason": transition.requires_reason,
        }
        for transition in machine.available(status, actor.role)
        if transition.guard not in FORM_ONLY_GUARDS
    ]


class FileUrlMixin:
    def _file_url(self, field_file) -> str:
        return ArtifactStorageService.url(field_file, self.context.get("request"))


class ProgramSerializer(serializers.ModelSerializer):
    class Meta:
        model = Program
        fields = ["id", "code", "name", "is_active"]


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["id", "code", "name", "description", "is_active"]


class TermSerializer(serializers.ModelSerializer):
    class Meta:
        model = Term
        fields = ["id", "program", "code", "name", "start_date", "end_date", "is_active"]


class CampusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Campus
        fields = ["id", "university", "name", "code", "location", "is_active"]


class UniversitySerializer(serializers.ModelSerializer):
    default_coordinator = serializers.SerializerMethodField()
    campuses = CampusSerializer(many=True, read_only=True)

    class Meta:
        model = University
        fields = [
            "id", "program", "name", "code", "location", "portal_login_enabled",
            "requires_bos_approval", "default_coordinator", "is_active", "campuses",
        ]

    def get_default_coordinator(self, obj):
        return user_brief(obj.default_coordinator)


class ContactSerializer(serializers.ModelSerializer):
    designation_display = serializers.CharField(source="get_designation_display", read_only=True)
    university_code = serializers.CharField(source="university.code", read_only=True)
    campus_name = serializers.CharField(source="campus.name", read_only=True, default=None)

    class Meta:
        model = UniversityContact
        fields = [
            "id", "university", "university_code", "campus", "campus_name", "name",
            "designation", "designation_display", "email", "phone", "has_portal_login",
        ]


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = [
            "id", "program", "code", "title", "description", "base_content_hours",
            "modules_json", "created_at", "updated_at",
        ]


class CourseVersionSerializer(FileUrlMixin, serializers.ModelSerializer):
    course_code = serializers.CharField(source="course.code", read_only=True)
    university_code = serializers.CharField(source="university.code", read_only=True,
                                            default=None)
    term_code = serializers.CharField(source="term.code", read_only=True, default=None)
    is_base = serializers.BooleanField(read_only=True)
    artifact_file_url = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    parent_version_label = serializers.CharField(source="parent_version.version_label",
                                                 read_only=True, default=None)

    class Meta:
        model = CourseVersion
        fields = [
            "id", "course", "course_code", "university", "university_code", "term",
            "term_code", "version_label", "publish_status", "is_base", "parent_version",
            "parent_version_label", "is_deviation_from_base", "deviation_summary",
            "artifact_url", "artifact_file_url", "artifact_original_name", "content_hours",
            "self_learning_hours", "changelog", "created_by", "created_at",
        ]

    def get_artifact_file_url(self, obj) -> str:
        return self._file_url(obj.artifact_file)

    def get_created_by(self, obj):
        return user_brief(obj.created_by)


def _version_brief(version: CourseVersion | None) -> dict | None:
    if version is None:
        return None
    return {
        "id": version.pk,
        "version_label": version.version_label,
        "is_base": version.is_base,
        "is_deviation_from_base": version.is_deviation_from_base,
    }


class RolloutListSerializer(serializers.ModelSerializer):
    university = serializers.SerializerMethodField()
    course = serializers.SerializerMethodField()
    term = serializers.SerializerMethodField()
    coordinator = serializers.SerializerMethodField()
    base_version = serializers.SerializerMethodField()
    active_version = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    open_request_count = serializers.SerializerMethodField()

    class Meta:
        model = CourseRollout
        fields = [
            "id", "university", "course", "term", "coordinator", "base_version",
            "active_version", "status", "status_display", "status_changed_at",
            "open_request_count", "shared_at", "closed_at", "updated_at",
        ]

    def get_university(self, obj):
        return {"id": obj.university_id, "code": obj.university.code,
                "name": obj.university.name}

    def get_course(self, obj):
        return {"id": obj.course_id, "code": obj.course.code, "title": obj.course.title}

    def get_term(self, obj):
        return {"id": obj.term_id, "code": obj.term.code, "name": obj.term.name}

    def get_coordinator(self, obj):
        return user_brief(obj.coordinator)

    def get_base_version(self, obj):
        return _version_brief(obj.base_version)

    def get_active_version(self, obj):
        return _version_brief(obj.active_version)

    def get_open_request_count(self, obj) -> int:
        annotated = getattr(obj, "open_request_count", None)
        return annotated if annotated is not None else open_change_request_count(obj)


class RolloutDetailSerializer(RolloutListSerializer):
    available_actions = serializers.SerializerMethodField()
    completion_blockers = serializers.SerializerMethodField()
    signoff = serializers.SerializerMethodField()
    requires_bos_approval = serializers.BooleanField(source="university.requires_bos_approval",
                                                     read_only=True)
    shared_by = serializers.SerializerMethodField()

    class Meta(RolloutListSerializer.Meta):
        fields = RolloutListSerializer.Meta.fields + [
            "skip_instructor_validation", "skip_validation_reason", "conflict_resolution_notes",
            "checklist_syllabus_aligned", "checklist_changes_implemented",
            "checklist_approvals_received", "checklist_course_links_available",
            "course_links_json", "requires_bos_approval", "shared_by", "available_actions",
            "completion_blockers", "signoff",
        ]

    def get_available_actions(self, obj):
        return _available_actions(rollout_state_machine, obj.status, self.context.get("actor"))

    def get_completion_blockers(self, obj):
        return completion_blockers(obj)

    def get_signoff(self, obj):
        return {
            "university_signoff": has_signoff_for_active_version(obj),
            "bos": has_bos_for_active_version(obj),
        }

    def get_shared_by(self, obj):
        return user_brief(obj.shared_by)


class ApprovalSerializer(FileUrlMixin, serializers.ModelSerializer):
    approval_type_display = serializers.CharField(source="get_approval_type_display",
                                                  read_only=True)
    version_label = serializers.CharField(source="course_version.version_label", read_only=True)
    evidence_file_url = serializers.SerializerMethodField()
    recorded_by = serializers.SerializerMethodField()

    class Meta:
        model = Approval
        fields = [
            "id", "rollout", "course_version", "version_label", "approval_type",
            "approval_type_display", "approver_contact", "approver_name", "decision",
            "decided_at", "evidence_url", "evidence_file_url", "notes", "recorded_by",
            "on_behalf_of", "created_at",
        ]

    def get_evidence_file_url(self, obj) -> str:
        return self._file_url(obj.evidence_file)

    def get_recorded_by(self, obj):
        return user_brief(obj.recorded_by)


class ValidationFeedbackSerializer(serializers.ModelSerializer):
    validator = serializers.SerializerMethodField()
    campus_name = serializers.CharField(source="campus.name", read_only=True, default=None)
    version_label = serializers.CharField(source="course_version.version_label", read_only=True)

    class Meta:
        model = ValidationFeedback
        fields = [
            "id", "rollout", "campus", "campus_name", "course_version", "version_label",
            "validator", "outcome", "is_non_syllabus_fix", "notes", "created_at",
        ]

    def get_validator(self, obj):
        return user_brief(obj.validator)


class SlotInfoSerializer(serializers.ModelSerializer):
    university_code = serializers.CharField(source="university.code", read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)
    term_code = serializers.CharField(source="term.code", read_only=True)
    fit_status = serializers.SerializerMethodField()

    class Meta:
        model = SlotInfo
        fields = [
            "id", "university", "university_code", "course", "course_code", "term", "term_code",
            "allotted_hours", "content_hours", "self_learning_hours", "notes", "fit_status",
            "updated_at",
        ]

    def get_fit_status(self, obj) -> str:
        return fit_status(obj.allotted_hours, obj.content_hours)


class ChangeRequestSerializer(serializers.ModelSerializer):
    university_code = serializers.CharField(source="university.code", read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)
    term_code = serializers.CharField(source="term.code", read_only=True)
    rollout_status = serializers.CharField(source="rollout.status", read_only=True)
    request_type_display = serializers.CharField(source="get_request_type_display",
                                                 read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    owner = serializers.SerializerMethodField()
    assigned_content = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    involved_teams = serializers.SerializerMethodField()
    resolved_in_version = serializers.SerializerMethodField()
    sla = serializers.SerializerMethodField()
    available_actions = serializers.SerializerMethodField()

    class Meta:
        model = ChangeRequest
        fields = [
            "id", "reference_code", "rollout", "rollout_status", "university",
            "university_code", "course", "course_code", "course_title", "term", "term_code",
            "request_type", "request_type_display", "target_module_or_topic", "description",
            "current_hours", "proposed_hours", "proposed_classroom_hours",
            "proposed_self_learning_hours", "source", "status", "status_display",
            "status_changed_at", "resolution_reason", "owner", "assigned_content",
            "involved_teams", "created_by", "on_behalf_of", "priority", "due_date",
            "resolved_in_version", "sla", "available_actions", "created_at", "updated_at",
        ]

    def get_owner(self, obj):
        return user_brief(obj.owner)

    def get_assigned_content(self, obj):
        return user_brief(obj.assigned_content)

    def get_created_by(self, obj):
        return user_brief(obj.created_by)

    def get_involved_teams(self, obj):
        return [{"id": team.pk, "code": team.code, "name": team.name}
                for team in obj.involved_teams.all()]

    def get_resolved_in_version(self, obj):
        return _version_brief(obj.resolved_in_version)

    def get_sla(self, obj):
        snapshot = sla_snapshot(obj)
        return {
            "status": snapshot.status,
            "working_days": obj.sla_working_days,
            "due_at": snapshot.effective_due_at,
            "remaining_seconds": snapshot.remaining_seconds,
            "paused_seconds": snapshot.paused_seconds,
        }

    def get_available_actions(self, obj):
        return _available_actions(change_request_state_machine, obj.status,
                                  self.context.get("actor"))


class CommunicationSerializer(FileUrlMixin, serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    contacts = ContactSerializer(many=True, read_only=True)
    attachment_file_url = serializers.SerializerMethodField()
    change_request_code = serializers.CharField(source="change_request.reference_code",
                                                read_only=True, default=None)

    class Meta:
        model = CommunicationEntry
        fields = [
            "id", "change_request", "change_request_code", "rollout", "entry_type", "channel",
            "visibility", "author", "on_behalf_of", "participants_text", "contacts",
            "occurred_at", "body", "external_id", "attachment_url", "attachment_file_url",
            "attachment_name", "created_at",
        ]

    def get_author(self, obj):
        return user_brief(obj.author)

    def get_attachment_file_url(self, obj) -> str:
        return self._file_url(obj.attachment_file)


class AuditLogSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    entity_type = serializers.CharField()
    rollout = serializers.UUIDField(source="rollout_id")
    change_request = serializers.UUIDField(source="change_request_id")
    actor = serializers.SerializerMethodField()
    on_behalf_of = serializers.CharField()
    event_type = serializers.CharField()
    from_status = serializers.CharField()
    to_status = serializers.CharField()
    before_data = serializers.SerializerMethodField()
    after_data = serializers.SerializerMethodField()
    duration_in_previous_status_sec = serializers.IntegerField()
    created_at = serializers.DateTimeField()

    def get_actor(self, obj):
        return user_brief(obj.actor)

    def _hides_internal(self) -> bool:
        actor = self.context.get("actor")
        return actor is not None and not can_view_internal_communications(actor)

    def get_before_data(self, obj):
        return {} if self._hides_internal() else obj.before_data

    def get_after_data(self, obj):
        return {} if self._hides_internal() else obj.after_data


class NotificationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationLog
        fields = [
            "id", "channel", "recipient_email", "subject", "body", "event_type", "rollout",
            "change_request", "status", "error_message", "created_at",
        ]


class AuthUserSerializer(serializers.Serializer):
    """Shape of ``/auth/me``."""

    def to_representation(self, instance):
        user, actor = instance
        profile = user.profile
        return {
            **user_brief(user),
            "role": actor.role,
            "role_display": profile.get_role_display(),
            "team": TeamSerializer(profile.team).data if profile.team else None,
            "program": ProgramSerializer(profile.program).data if profile.program else None,
            "university": {"id": profile.university_id, "code": profile.university.code,
                           "name": profile.university.name} if profile.university else None,
            "campus": {"id": profile.campus_id, "name": profile.campus.name}
            if profile.campus else None,
            "is_read_only": actor.is_read_only,
        }
