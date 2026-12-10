"""Response shapes. Views pass ``actor`` and ``request`` in the serializer context."""

from django.urls import reverse
from rest_framework import serializers

from adaptation.constants.enums import (
    CSI_HEAD_REVIEW_STATUSES,
    UNIVERSITY_ROLES,
    WAITING_ON_BY_STATUS,
    RolloutStatus,
)
from adaptation.constants.permissions import Permission
from adaptation.domain.access_policy import can_view_internal
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.interactors.common import edit_sla_snapshot
from adaptation.models import (
    CommunicationEntry,
    Course,
    CourseRollout,
    CourseVersion,
    Program,
    Term,
    University,
    UniversityContact,
)

# A Head approval reaches the university simply as "CSI sent it for your review".
HEAD_APPROVAL_EVENTS_AS_SEEN_BY_UNIVERSITY = {
    "status_changed:approve_and_send": "sent_to_university",
    "status_changed:submit_to_csi_head": "sent_to_university",
}


def _is_university(context) -> bool:
    actor = context.get("actor")
    return actor is not None and actor.is_university_scoped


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
    actions = []
    for transition in machine.available(status, actor.role):
        target = machine.target(transition, actor.role)
        actions.append({
            "action": transition.action,
            "label": transition.label,
            "to_state": target,
            "requires_reason": transition.requires_reason,
            "needs_head_approval": transition.approved_state not in (None, target),
            "needs_on_behalf_of": transition.permission == Permission.REVIEW_ROLLOUT
            and actor.role not in UNIVERSITY_ROLES,
        })
    return actions


def sla_brief(snapshot) -> dict | None:
    if snapshot is None:
        return None
    return {"status": snapshot.status, "due_at": snapshot.due_at,
            "remaining_seconds": snapshot.remaining_seconds}


def version_brief(version: CourseVersion | None, university_code: str | None = None) -> dict | None:
    if version is None:
        return None
    return {
        "id": version.pk,
        "label": version.label,
        "is_base": version.is_base,
        "university_code": None if version.is_base else university_code,
        "created_at": version.created_at,
    }


class ProgramSerializer(serializers.ModelSerializer):
    class Meta:
        model = Program
        fields = ["id", "code", "name", "is_active"]


class TermSerializer(serializers.ModelSerializer):
    class Meta:
        model = Term
        fields = ["id", "program", "code", "name", "start_date", "end_date", "is_active"]


class UniversitySerializer(serializers.ModelSerializer):
    default_coordinator = serializers.SerializerMethodField()

    class Meta:
        model = University
        fields = [
            "id", "program", "name", "code", "location", "portal_login_enabled",
            "default_coordinator", "is_active",
        ]

    def get_default_coordinator(self, obj):
        return user_brief(obj.default_coordinator)


class ContactSerializer(serializers.ModelSerializer):
    designation_display = serializers.CharField(source="get_designation_display", read_only=True)
    university_code = serializers.CharField(source="university.code", read_only=True)

    class Meta:
        model = UniversityContact
        fields = [
            "id", "university", "university_code", "name", "designation", "designation_display",
            "email", "phone", "has_portal_login",
        ]


class CourseSerializer(serializers.ModelSerializer):
    latest_base_version = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = ["id", "program", "code", "title", "description", "latest_base_version",
                  "created_at", "updated_at"]

    def get_latest_base_version(self, obj):
        return version_brief(
            obj.versions.filter(rollout__isnull=True).order_by("-version_number").first()
        )


class CourseVersionSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(source="course.code", read_only=True)
    university_code = serializers.CharField(source="rollout.university.code", read_only=True,
                                            default=None)
    label = serializers.CharField(read_only=True)
    is_base = serializers.BooleanField(read_only=True)
    artifact_file_url = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()

    class Meta:
        model = CourseVersion
        fields = [
            "id", "course", "course_code", "rollout", "university_code", "version_number",
            "label", "is_base", "artifact_url", "artifact_file_url", "artifact_original_name",
            "notes", "created_by", "created_at",
        ]

    def get_artifact_file_url(self, obj) -> str:
        return reverse("version-document", args=[obj.pk]) if obj.artifact_file else ""

    def get_created_by(self, obj):
        return user_brief(obj.created_by)


class RolloutListSerializer(serializers.ModelSerializer):
    university = serializers.SerializerMethodField()
    course = serializers.SerializerMethodField()
    term = serializers.SerializerMethodField()
    coordinator = serializers.SerializerMethodField()
    base_version = serializers.SerializerMethodField()
    current_version = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    waiting_on = serializers.SerializerMethodField()
    edit_sla = serializers.SerializerMethodField()
    newer_base_version_number = serializers.SerializerMethodField()

    class Meta:
        model = CourseRollout
        fields = [
            "id", "university", "course", "term", "coordinator", "base_version",
            "current_version", "status", "status_display", "status_changed_at", "waiting_on",
            "edit_sla", "edits_requested_at", "newer_base_version_number", "raised_at",
            "sent_to_university_at", "approved_at", "live_at", "updated_at",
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
        return version_brief(obj.base_version)

    def get_current_version(self, obj):
        return version_brief(obj.current_version, obj.university.code)

    def get_waiting_on(self, obj) -> str:
        return WAITING_ON_BY_STATUS[obj.status]

    def get_edit_sla(self, obj):
        return sla_brief(edit_sla_snapshot(obj))

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if _is_university(self.context):
            data["current_version"] = version_brief(instance.released_version,
                                                    instance.university.code)
            if instance.status in CSI_HEAD_REVIEW_STATUSES:
                masked = RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY
                data.update(status=masked, status_display=masked.label,
                            waiting_on=WAITING_ON_BY_STATUS[masked])
        return data

    def get_newer_base_version_number(self, obj) -> int | None:
        """Latest base number when it's newer than the base this rollout started from and
        was uploaded after the rollout's current version (a later upload counts as merged)."""
        actor = self.context.get("actor")
        if actor is None or not can_view_internal(actor):
            return None
        if hasattr(obj, "latest_base_version_number"):
            number, created_at = obj.latest_base_version_number, obj.latest_base_created_at
        else:
            latest = (obj.course.versions.filter(rollout__isnull=True)
                      .order_by("-version_number").first())
            number, created_at = latest.version_number, latest.created_at
        if number > obj.base_version.version_number and created_at > obj.current_version.created_at:
            return number
        return None


class RolloutDetailSerializer(RolloutListSerializer):
    approved_by = serializers.SerializerMethodField()
    raised_by = serializers.SerializerMethodField()
    released_version = serializers.SerializerMethodField()
    available_actions = serializers.SerializerMethodField()
    versions = serializers.SerializerMethodField()

    class Meta(RolloutListSerializer.Meta):
        fields = RolloutListSerializer.Meta.fields + [
            "approved_by", "approval_note", "approval_on_behalf_of", "raised_by",
            "released_version", "available_actions", "versions",
        ]

    def get_approved_by(self, obj):
        return user_brief(obj.approved_by)

    def get_raised_by(self, obj):
        return user_brief(obj.raised_by)

    def get_released_version(self, obj):
        return version_brief(obj.released_version, obj.university.code)

    def get_available_actions(self, obj):
        return _available_actions(rollout_state_machine, obj.status, self.context.get("actor"))

    def get_versions(self, obj):
        """Newest first, ending with the base version the rollout started from.

        Universities see only what the CSI Head released to them."""
        own = obj.versions.select_related("course", "created_by").order_by("-version_number")
        if _is_university(self.context):
            released = obj.released_version
            if released is None or released.is_base:
                own = own.none()
            else:
                own = own.filter(version_number__lte=released.version_number)
        return CourseVersionSerializer([*own, obj.base_version], many=True,
                                       context=self.context).data


class CommunicationSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    contacts = ContactSerializer(many=True, read_only=True)
    attachment_file_url = serializers.SerializerMethodField()

    class Meta:
        model = CommunicationEntry
        fields = [
            "id", "course", "rollout", "entry_type", "channel",
            "visibility", "author", "on_behalf_of", "participants_text", "contacts",
            "occurred_at", "body", "attachment_url", "attachment_file_url", "attachment_name",
            "created_at",
        ]

    def get_author(self, obj):
        return user_brief(obj.author)

    def get_attachment_file_url(self, obj) -> str:
        return reverse("communication-attachment", args=[obj.pk]) if obj.attachment_file else ""


class AuditLogSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    entity_type = serializers.CharField()
    rollout = serializers.UUIDField(source="rollout_id")
    course = serializers.UUIDField(source="course_id")
    actor = serializers.SerializerMethodField()
    on_behalf_of = serializers.CharField()
    event_type = serializers.SerializerMethodField()
    from_status = serializers.SerializerMethodField()
    to_status = serializers.CharField()
    before_data = serializers.SerializerMethodField()
    after_data = serializers.SerializerMethodField()
    duration_in_previous_status_sec = serializers.IntegerField()
    created_at = serializers.DateTimeField()

    def get_actor(self, obj):
        return user_brief(obj.actor)

    def _hides_internal(self) -> bool:
        actor = self.context.get("actor")
        return actor is not None and not can_view_internal(actor)

    def get_event_type(self, obj):
        if self._hides_internal():
            return HEAD_APPROVAL_EVENTS_AS_SEEN_BY_UNIVERSITY.get(obj.event_type, obj.event_type)
        return obj.event_type

    def get_from_status(self, obj):
        if self._hides_internal() and obj.from_status in CSI_HEAD_REVIEW_STATUSES:
            return ""
        return obj.from_status

    def get_before_data(self, obj):
        return {} if self._hides_internal() else obj.before_data

    def get_after_data(self, obj):
        return {} if self._hides_internal() else obj.after_data


class NotificationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    actor = serializers.SerializerMethodField()
    rollout = serializers.UUIDField(source="rollout_id")
    course = serializers.UUIDField(source="course_id")
    read_at = serializers.DateTimeField()
    created_at = serializers.DateTimeField()

    def get_actor(self, obj):
        return user_brief(obj.audit_log.actor)


class AuthUserSerializer(serializers.Serializer):
    """Shape of ``/auth/me``."""

    def to_representation(self, instance):
        user, actor = instance
        profile = user.profile
        return {
            **user_brief(user),
            "role": actor.role,
            "role_display": profile.get_role_display(),
            "program": ProgramSerializer(profile.program).data if profile.program else None,
            "university": {"id": profile.university_id, "code": profile.university.code,
                           "name": profile.university.name} if profile.university else None,
            "permissions": actor.permissions,
        }
