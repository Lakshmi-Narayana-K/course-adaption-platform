"""Response shapes. Views pass ``actor`` and ``request`` in the serializer context."""

from collections import defaultdict

from django.urls import reverse
from rest_framework import serializers

from adaptation.constants.enums import (
    CSI_HEAD_REVIEW_STATUSES,
    STATUS_AS_SEEN_BY_UNIVERSITY,
    WAITING_ON_BY_STATUS,
    ReviewStatus,
    RolloutStatus,
)
from adaptation.domain.access_policy import can_view_internal
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.interactors.common import edit_sla_snapshot
from adaptation.interactors.courses import approved_base_versions
from adaptation.interactors.rollouts import awaits_beta_approval, can_reveal_beta_access
from adaptation.models import (
    AuditLog,
    CommunicationEntry,
    ContentTeam,
    Course,
    CourseEditProposal,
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
    "status_changed:send_to_university": "sent_to_university",
}
REQUESTED_BY = {
    "request_edits": "university",
    "request_changes": "csi_head",
    "request_content_fixes": "csi_team",
    "request_beta_changes": "university",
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
        actions.append({
            "action": transition.action,
            "label": transition.label,
            "to_state": transition.to_state,
            "requires_reason": transition.requires_reason,
        })
    return actions


def _edit_brief(edit, show_progress: bool) -> dict:
    """A university sees which edits were done only once the revision reaches it."""
    return {
        "id": edit.pk,
        "description": edit.description,
        "added_later": edit.added_later,
        "done": bool(edit.done_at) if show_progress else None,
        "done_at": edit.done_at if show_progress else None,
        "done_by": user_brief(edit.done_by) if show_progress else None,
    }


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
        "review_status": version.review_status,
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


class CourseEditProposalSerializer(serializers.ModelSerializer):
    proposed_by = serializers.SerializerMethodField()
    reviewed_by = serializers.SerializerMethodField()
    course_code = serializers.CharField(source="course.code", read_only=True)

    class Meta:
        model = CourseEditProposal
        fields = ["id", "course", "course_code", "proposed_data", "previous_data", "status",
                  "proposed_by", "reviewed_by", "reviewed_at", "review_note", "created_at"]

    def get_proposed_by(self, obj):
        return user_brief(obj.proposed_by)

    def get_reviewed_by(self, obj):
        return user_brief(obj.reviewed_by)


class CourseSerializer(serializers.ModelSerializer):
    """``pending_base_version`` and ``pending_edit`` are the coordinator's changes waiting for
    the CSI Head, or the latest one the Head sent back; hidden from universities."""

    latest_base_version = serializers.SerializerMethodField()
    pending_base_version = serializers.SerializerMethodField()
    pending_edit = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = ["id", "program", "code", "title", "description", "latest_base_version",
                  "pending_base_version", "pending_edit", "created_at", "updated_at"]

    def get_latest_base_version(self, obj):
        return version_brief(approved_base_versions(obj).first())

    def get_pending_base_version(self, obj):
        if _is_university(self.context):
            return None
        latest = (obj.versions.filter(rollout__isnull=True).select_related("created_by",
                                                                            "reviewed_by")
                  .order_by("-version_number").first())
        if latest is None or latest.review_status not in (ReviewStatus.AWAITING_CSI_HEAD,
                                                          ReviewStatus.CHANGES_REQUESTED):
            return None
        return CourseVersionSerializer(latest, context=self.context).data

    def get_pending_edit(self, obj):
        if _is_university(self.context):
            return None
        latest = obj.edit_proposals.select_related("proposed_by", "reviewed_by").first()
        if latest is None or latest.status not in (ReviewStatus.AWAITING_CSI_HEAD,
                                                   ReviewStatus.CHANGES_REQUESTED):
            return None
        return CourseEditProposalSerializer(latest, context=self.context).data


class CourseVersionSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(source="course.code", read_only=True)
    university_code = serializers.CharField(source="rollout.university.code", read_only=True,
                                            default=None)
    label = serializers.CharField(read_only=True)
    is_base = serializers.BooleanField(read_only=True)
    artifact_file_url = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    reviewed_by = serializers.SerializerMethodField()
    review_status_display = serializers.CharField(source="get_review_status_display",
                                                  read_only=True)

    class Meta:
        model = CourseVersion
        fields = [
            "id", "course", "course_code", "rollout", "university_code", "version_number",
            "label", "is_base", "artifact_url", "artifact_file_url", "artifact_original_name",
            "notes", "created_by", "created_at", "review_status", "review_status_display",
            "reviewed_by", "reviewed_at", "review_note",
        ]

    def get_reviewed_by(self, obj):
        return user_brief(obj.reviewed_by)

    def get_artifact_file_url(self, obj) -> str:
        return reverse("version-document", args=[obj.pk]) if obj.artifact_file else ""

    def get_created_by(self, obj):
        return user_brief(obj.created_by)


class ContentTeamSerializer(serializers.ModelSerializer):
    members = serializers.SerializerMethodField()

    class Meta:
        model = ContentTeam
        fields = ["id", "name", "members"]

    def get_members(self, obj) -> list[dict]:
        return [user_brief(user) for user in obj.members.all()]


# The university follows the content phase by stage; the team and its notes stay internal.
CONTENT_FIELDS_HIDDEN_FROM_UNIVERSITY = ("content_team", "content_stage_note")
# The beta reaches the university only once CSI shares it.
BETA_FIELDS_SHARED_WITH_UNIVERSITY = ("beta_url", "has_beta_access", "can_reveal_beta_access")
# Production details reach the university only once the course is live.
PROD_FIELDS_SHARED_WHEN_LIVE = ("prod_url", "pushed_to_prod_at", "has_prod_access",
                                "can_reveal_prod_access")

# Events that set the content stage; the latest one's note explains the current stage.
CONTENT_STAGE_EVENTS = ("content_stage_updated", "status_changed:hand_over_to_content",
                        "status_changed:request_content_fixes")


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
    content_team = serializers.SerializerMethodField()
    content_stage_display = serializers.CharField(source="get_content_stage_display",
                                                  read_only=True)

    class Meta:
        model = CourseRollout
        fields = [
            "id", "university", "course", "term", "coordinator", "base_version",
            "current_version", "status", "status_display", "status_changed_at", "waiting_on",
            "edit_sla", "edits_requested_at", "newer_base_version_number", "raised_at",
            "sent_to_university_at", "approved_at", "handed_to_content_at", "content_team",
            "content_stage", "content_stage_display", "ready_for_testing_at", "live_at",
            "updated_at",
        ]

    def get_content_team(self, obj):
        team = obj.content_team
        return {"id": team.pk, "name": team.name} if team else None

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
            hidden = CONTENT_FIELDS_HIDDEN_FROM_UNIVERSITY
            if instance.beta_shared_with_university_at is None:
                hidden += BETA_FIELDS_SHARED_WITH_UNIVERSITY
            if instance.status != RolloutStatus.LIVE:
                hidden += PROD_FIELDS_SHARED_WHEN_LIVE
            for field in hidden:
                if field in data:
                    data[field] = None
            masked = STATUS_AS_SEEN_BY_UNIVERSITY.get(instance.status)
            if masked is not None:
                data.update(status=masked, status_display=masked.label,
                            waiting_on=WAITING_ON_BY_STATUS[masked])
        return data

    def get_newer_base_version_number(self, obj) -> int | None:
        """Latest approved base number when it's newer than the base this rollout started from
        and was approved after the rollout's current version (a later upload counts as merged).
        Live rollouts are done, so they are never flagged."""
        actor = self.context.get("actor")
        if actor is None or not can_view_internal(actor) or obj.status == RolloutStatus.LIVE:
            return None
        if hasattr(obj, "latest_base_version_number"):
            number, available_at = obj.latest_base_version_number, obj.latest_base_created_at
        else:
            latest = approved_base_versions(obj.course).first()
            number = latest.version_number if latest else None
            available_at = latest and (latest.reviewed_at or latest.created_at)
        if (number is not None and number > obj.base_version.version_number
                and available_at > obj.current_version.created_at):
            return number
        return None


class RolloutDetailSerializer(RolloutListSerializer):
    approved_by = serializers.SerializerMethodField()
    raised_by = serializers.SerializerMethodField()
    released_version = serializers.SerializerMethodField()
    available_actions = serializers.SerializerMethodField()
    versions = serializers.SerializerMethodField()
    requests = serializers.SerializerMethodField()
    has_beta_access = serializers.SerializerMethodField()
    can_reveal_beta_access = serializers.SerializerMethodField()
    content_stage_note = serializers.SerializerMethodField()
    has_prod_access = serializers.SerializerMethodField()
    can_reveal_prod_access = serializers.SerializerMethodField()

    class Meta(RolloutListSerializer.Meta):
        fields = RolloutListSerializer.Meta.fields + [
            "approved_by", "approval_note", "approval_on_behalf_of", "raised_by",
            "released_version", "available_actions", "versions", "requests", "beta_url",
            "has_beta_access", "can_reveal_beta_access", "content_stage_note", "prod_url",
            "pushed_to_prod_at", "has_prod_access", "can_reveal_prod_access",
        ]

    def get_has_prod_access(self, obj) -> bool:
        return bool(obj.prod_access_encrypted)

    def get_can_reveal_prod_access(self, obj) -> bool:
        actor = self.context.get("actor")
        return bool(actor and obj.prod_access_encrypted
                    and (can_view_internal(actor) or obj.status == RolloutStatus.LIVE))

    def get_content_stage_note(self, obj) -> dict | None:
        if obj.status != RolloutStatus.WITH_CONTENT_TEAM:
            return None
        latest = (obj.audit_logs.filter(event_type__in=CONTENT_STAGE_EVENTS)
                  .select_related("actor").order_by("-created_at").first())
        note = latest and latest.after_data.get("note")
        if not note:
            return None
        return {"note": note, "by": user_brief(latest.actor), "at": latest.created_at}

    def get_has_beta_access(self, obj) -> bool:
        return bool(obj.beta_access_encrypted)

    def get_can_reveal_beta_access(self, obj) -> bool:
        actor = self.context.get("actor")
        if actor is None or not obj.beta_access_encrypted:
            return False
        return can_reveal_beta_access(actor, obj)

    def get_requests(self, obj) -> list[dict]:
        """Every round of changes asked for, newest first.

        A university round stays open until CSI sends a revision; a CSI Head round until the
        coordinator resubmits; a CSI round to the content team until they hand back for
        testing. Universities see only their own rounds, and a revision waiting for the Head
        still counts as open for them.
        """
        logs = (AuditLog.objects.filter(rollout=obj, event_type__startswith="status_changed:")
                .select_related("actor__profile").order_by("created_at"))
        edits_by_round = defaultdict(list)
        for edit in obj.requested_edits.select_related("done_by__profile"):
            edits_by_round[str(edit.request_log_id)].append(edit)
        rounds = []
        for log in logs:
            action = log.event_type.split(":", 1)[1]
            if action in REQUESTED_BY:
                rounds.append({
                    "id": str(log.pk),
                    "requested_by": REQUESTED_BY[action],
                    "about": "beta" if action == "request_beta_changes" else "document",
                    "requested_by_user": user_brief(log.actor),
                    "requested_at": log.created_at,
                    "reason": log.after_data.get("note", ""),
                    "version": log.after_data.get("version"),
                    "state": "open",
                    "addressed_at": None,
                    "addressed_version": None,
                    "edits": edits_by_round.get(str(log.pk), []),
                })
                continue
            for round_ in rounds:
                if round_["state"] == "addressed":
                    continue
                if round_["about"] == "beta":
                    if log.to_status == RolloutStatus.UNIVERSITY_BETA_REVIEW:
                        round_.update(state="addressed", addressed_at=log.created_at)
                    continue
                if round_["requested_by"] == "csi_team":
                    if log.to_status in (RolloutStatus.READY_FOR_CSI_TESTING,
                                         RolloutStatus.PRODUCTION_CHECK):
                        round_.update(state="addressed", addressed_at=log.created_at)
                    continue
                if log.to_status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW:
                    round_.update(state="addressed", addressed_at=log.created_at,
                                  addressed_version=log.after_data.get("released_version"))
                elif log.to_status == RolloutStatus.AWAITING_CSI_HEAD:
                    if round_["requested_by"] == "csi_head":
                        round_.update(state="addressed", addressed_at=log.created_at)
                    else:
                        round_["state"] = "with_csi_head"
        if _is_university(self.context):
            rounds = [{**round_, "state": "open" if round_["state"] == "with_csi_head"
                       else round_["state"]}
                      for round_ in rounds if round_["requested_by"] == "university"]
        university = _is_university(self.context)
        for round_ in rounds:
            show_progress = not university or round_["state"] == "addressed"
            round_["edits"] = [_edit_brief(edit, show_progress) for edit in round_["edits"]]
        return rounds[::-1]

    def get_approved_by(self, obj):
        return user_brief(obj.approved_by)

    def get_raised_by(self, obj):
        return user_brief(obj.raised_by)

    def get_released_version(self, obj):
        return version_brief(obj.released_version, obj.university.code)

    def get_available_actions(self, obj):
        actions = _available_actions(rollout_state_machine, obj.status, self.context.get("actor"))
        if awaits_beta_approval(obj):
            actions = [item for item in actions if item["action"] != "push_to_production"]
        return actions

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
        if not self._hides_internal():
            return obj.from_status
        if obj.from_status in CSI_HEAD_REVIEW_STATUSES:
            return ""
        return STATUS_AS_SEEN_BY_UNIVERSITY.get(obj.from_status, obj.from_status)

    def get_before_data(self, obj):
        return {} if self._hides_internal() else obj.before_data

    def get_after_data(self, obj):
        return {} if self._hides_internal() else obj.after_data


class NotificationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    detail = serializers.CharField()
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
