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
from adaptation.domain.slots import compute_calendar_capacity, compute_slot_feasibility
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.interactors.common import edit_sla_snapshot, holidays
from adaptation.interactors.courses import approved_base_versions
from adaptation.models import (
    AuditLog,
    Batch,
    CommunicationEntry,
    ContentTeam,
    Course,
    CourseEditProposal,
    CourseRollout,
    CourseVersion,
    DeliveryFeedback,
    Program,
    RolloutDeviation,
    Term,
    University,
    UniversityRequirement,
    UniversityContact,
    UniversityTermCalendar,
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
    "return_to_csi": "program_ops",
}


def _is_university(context) -> bool:
    actor = context.get("actor")
    return actor is not None and actor.is_university_scoped


def user_brief(user) -> dict | None:
    if user is None:
        return None
    profile = getattr(user, "profile", None)
    uni = profile.university if profile and profile.university_id else None
    return {
        "id": user.pk,
        "username": user.username,
        "full_name": user.get_full_name() or user.username,
        "email": user.email,
        "role": profile.role if profile else None,
        "role_display": profile.get_role_display() if profile else None,
        "university_code": uni.code if uni else None,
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


def _edit_brief(edit, show_progress: bool, university_code: str = "") -> dict:
    """A university sees which edits were done only once the revision reaches it."""
    addressed = None
    if show_progress and edit.addressed_in_version_id:
        addressed = version_brief(edit.addressed_in_version, university_code or None)
    return {
        "id": edit.pk,
        "description": edit.description,
        "added_later": edit.added_later,
        "done": bool(edit.done_at) if show_progress else None,
        "done_at": edit.done_at if show_progress else None,
        "done_by": user_brief(edit.done_by) if show_progress else None,
        "addressed_in_version": addressed,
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
    adaptation_calendar_ready = serializers.SerializerMethodField()

    class Meta:
        model = Term
        fields = [
            "id", "program", "code", "name", "start_date", "end_date", "is_active",
            "adaptation_calendar_ready",
        ]

    def get_adaptation_calendar_ready(self, obj):
        university_id = self.context.get("university_id")
        if not university_id:
            return None
        from adaptation.models import UniversityTermCalendar

        return UniversityTermCalendar.objects.filter(university_id=university_id, term_id=obj.pk).exists()


class BatchSerializer(serializers.ModelSerializer):
    intake_display = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    universities = serializers.SerializerMethodField()
    semesters = serializers.SerializerMethodField()
    curriculum = serializers.SerializerMethodField()

    class Meta:
        model = Batch
        fields = [
            "id", "program", "name", "intake_year", "intake_label", "intake_display",
            "display_name", "start_date", "total_semesters", "current_semester_number",
            "universities", "semesters", "curriculum", "is_active", "created_at", "updated_at",
        ]

    def get_universities(self, obj):
        return [
            {"id": u.pk, "code": u.code, "name": u.name}
            for u in obj.universities.all().order_by("code")
        ]

    def get_semesters(self, obj):
        """Current and next semesters first, followed by remaining semesters, with derived dates."""
        ordered: list[int] = []
        for s in (obj.current_semester_number, obj.current_semester_number + 1):
            if 1 <= s <= obj.total_semesters and s not in ordered:
                ordered.append(s)
        for s in range(1, obj.total_semesters + 1):
            if s not in ordered:
                ordered.append(s)
        rows = []
        for sem in ordered:
            start, end = obj.semester_date_range(sem)
            rows.append({
                "semester_number": sem,
                "label": obj.semester_label(sem),
                "label_with_dates": obj.semester_label(sem, include_dates=True),
                "start_date": start,
                "end_date": end,
                "is_current": sem == obj.current_semester_number,
                "is_next": sem == obj.current_semester_number + 1,
            })
        return rows

    def get_curriculum(self, obj):
        grouped: dict[int, list[dict]] = defaultdict(list)
        for entry in obj.curriculum_courses.all():
            if entry.course.archived_at is None:
                grouped[entry.semester_number].append({
                    "course_id": entry.course_id,
                    "course_code": entry.course.code,
                    "course_title": entry.course.title,
                })
        return [
            {"semester_number": sem, "courses": courses}
            for sem, courses in sorted(grouped.items())
        ]


class UniversityTermCalendarSerializer(serializers.ModelSerializer):
    university = serializers.SerializerMethodField()
    term = serializers.SerializerMethodField()
    batch = serializers.SerializerMethodField()
    semester_label = serializers.SerializerMethodField()
    updated_by = serializers.SerializerMethodField()
    raw_working_days = serializers.SerializerMethodField()
    net_teaching_days = serializers.SerializerMethodField()
    teaching_weeks = serializers.SerializerMethodField()

    class Meta:
        model = UniversityTermCalendar
        fields = [
            "id", "university", "term", "batch", "semester_number", "semester_label",
            "start_date", "end_date", "teaching_days_per_week",
            "exam_prep_days", "excluded_days", "buffer_slots", "notes", "updated_by",
            "raw_working_days", "net_teaching_days", "teaching_weeks", "updated_at",
        ]

    def _capacity(self, obj):
        cache = self.context.setdefault("_capacity_cache", {})
        if obj.pk not in cache:
            holiday_dates = self.context.get("holidays")
            if holiday_dates is None:
                holiday_dates = holidays()
                self.context["holidays"] = holiday_dates
            cache[obj.pk] = compute_calendar_capacity(
                start_date=obj.start_date,
                end_date=obj.end_date,
                teaching_days_per_week=obj.teaching_days_per_week,
                exam_prep_days=obj.exam_prep_days,
                excluded_days=obj.excluded_days,
                holidays=holiday_dates,
            )
        return cache[obj.pk]

    def get_university(self, obj):
        return {"id": obj.university_id, "code": obj.university.code,
                "name": obj.university.name}

    def get_term(self, obj):
        if not obj.term_id:
            return None
        return {"id": obj.term_id, "code": obj.term.code, "name": obj.term.name}

    def get_batch(self, obj):
        if not obj.batch_id:
            return None
        return {
            "id": obj.batch_id,
            "name": obj.batch.name,
            "display_name": obj.batch.display_name,
            "intake_year": obj.batch.intake_year,
        }

    def get_semester_label(self, obj) -> str:
        if obj.batch_id and obj.semester_number:
            return obj.batch.semester_label(obj.semester_number, include_dates=True)
        return obj.term.name if obj.term_id else ""

    def get_updated_by(self, obj):
        return user_brief(obj.updated_by)

    def get_raw_working_days(self, obj) -> int:
        return self._capacity(obj).raw_working_days

    def get_net_teaching_days(self, obj) -> int:
        return self._capacity(obj).net_teaching_days

    def get_teaching_weeks(self, obj) -> float:
        return self._capacity(obj).teaching_weeks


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
    portal_user = serializers.SerializerMethodField()

    class Meta:
        model = UniversityContact
        fields = [
            "id", "university", "university_code", "name", "designation", "designation_display",
            "email", "phone", "has_portal_login", "portal_user",
        ]

    def get_portal_user(self, obj):
        return user_brief(obj.user)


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
    weekly_ltp_classes = serializers.IntegerField(read_only=True)

    class Meta:
        model = Course
        fields = [
            "id", "program", "code", "title", "description", "credits", "credits_override_note",
            "lecture_classes_per_week", "tutorial_classes_per_week", "practice_classes_per_week",
            "weekly_ltp_classes", "is_test_data", "latest_base_version", "pending_base_version",
            "pending_edit", "created_at", "updated_at",
        ]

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


# Post-approval internal fields: the university's role ends at document approval.
CONTENT_FIELDS_HIDDEN_FROM_UNIVERSITY = (
    "handed_to_content_at", "content_team", "content_stage", "content_stage_display",
    "content_stage_note", "learning_portal_url", "prod_sequence_url",
    "prod_sequence_submitted_at", "estimated_slots_required",
    "lecture_classes_per_week", "tutorial_classes_per_week", "practice_classes_per_week",
    "available_slots_note", "slot_summary", "slot_feasibility", "slot_overflow_override_reason",
    "handed_to_program_ops_at", "teachos_loaded_at", "teachos_reference",
)

# Events that set the content stage; the latest one's note explains the current stage.
CONTENT_STAGE_EVENTS = ("content_stage_updated", "status_changed:hand_over_to_content",
                        "status_changed:request_content_fixes")


class RolloutListSerializer(serializers.ModelSerializer):
    university = serializers.SerializerMethodField()
    course = serializers.SerializerMethodField()
    term = serializers.SerializerMethodField()
    batch = serializers.SerializerMethodField()
    semester_label = serializers.CharField(read_only=True)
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
    initiated_by_side_display = serializers.CharField(source="get_initiated_by_side_display",
                                                      read_only=True)
    slot_summary = serializers.SerializerMethodField()

    class Meta:
        model = CourseRollout
        fields = [
            "id", "university", "course", "term", "batch", "semester_number", "semester_label",
            "coordinator", "base_version",
            "current_version", "status", "status_display", "status_changed_at", "waiting_on",
            "edit_sla", "edits_requested_at", "newer_base_version_number", "is_tentative",
            "initiated_by_side", "initiated_by_side_display", "adaptation_request_note",
            "adaptation_decline_reason", "slot_overflow_override_reason", "raised_at",
            "sent_to_university_at", "approved_at", "approval_reference_url",
            "bos_meeting_date", "bos_resolution_reference", "bos_minutes_url",
            "handed_to_content_at", "content_team", "content_stage", "content_stage_display",
            "learning_portal_url", "prod_sequence_url", "prod_sequence_submitted_at",
            "estimated_slots_required", "lecture_classes_per_week", "tutorial_classes_per_week",
            "practice_classes_per_week", "available_slots_note", "slot_summary",
            "handed_to_program_ops_at", "teachos_loaded_at", "teachos_reference",
            "live_at", "completed_at", "updated_at",
        ]

    def _calendar_for(self, obj):
        batch_cal_map = self.context.get("batch_calendars_by_key")
        if obj.batch_id and obj.semester_number:
            if batch_cal_map is not None:
                found = batch_cal_map.get((obj.university_id, obj.batch_id, obj.semester_number))
                if found is not None:
                    return found
            else:
                found = UniversityTermCalendar.objects.filter(
                    university_id=obj.university_id,
                    batch_id=obj.batch_id,
                    semester_number=obj.semester_number,
                ).first()
                if found is not None:
                    return found
        cal_map = self.context.get("calendars_by_key")
        if cal_map is not None:
            return cal_map.get((obj.university_id, obj.term_id))
        if not obj.term_id:
            return None
        return UniversityTermCalendar.objects.filter(
            university_id=obj.university_id, term_id=obj.term_id, batch__isnull=True,
        ).first()

    def _holidays(self):
        dates = self.context.get("holiday_dates")
        return dates if dates is not None else holidays()

    def get_slot_summary(self, obj) -> dict | None:
        if _is_university(self.context):
            return None
        result = compute_slot_feasibility(
            calendar=self._calendar_for(obj),
            course=obj.course,
            rollout=obj,
            holidays=self._holidays(),
        )
        return {
            "status": result.status,
            "status_display": result.status_display,
            "required_slots": result.required_slots,
            "total_available_slots": result.total_available_slots,
            "delta": result.delta,
            "ltp_label": (
                f"{result.effective_ltp.lecture}-{result.effective_ltp.tutorial}-"
                f"{result.effective_ltp.practice}"
            ) if result.effective_ltp.weekly_total > 0 else "",
            "ltp_source": result.effective_ltp.source,
            "weekly_ltp_classes": result.effective_ltp.weekly_total,
        }

    def get_content_team(self, obj):
        team = obj.content_team
        return {"id": team.pk, "name": team.name} if team else None

    def get_university(self, obj):
        return {"id": obj.university_id, "code": obj.university.code,
                "name": obj.university.name}

    def get_course(self, obj):
        return {"id": obj.course_id, "code": obj.course.code, "title": obj.course.title}

    def get_term(self, obj):
        if not obj.term_id:
            return None
        return {"id": obj.term_id, "code": obj.term.code, "name": obj.term.name}

    def get_batch(self, obj):
        if not obj.batch_id:
            return None
        return {
            "id": obj.batch_id,
            "name": obj.batch.name,
            "display_name": obj.batch.display_name,
            "intake_year": obj.batch.intake_year,
        }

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
            for field in CONTENT_FIELDS_HIDDEN_FROM_UNIVERSITY:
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
        if (
            actor is None
            or not can_view_internal(actor)
            or obj.status in (RolloutStatus.LIVE, RolloutStatus.COMPLETED)
        ):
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


class RolloutDeviationSerializer(serializers.ModelSerializer):
    recorded_by = serializers.SerializerMethodField()
    category_display = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = RolloutDeviation
        fields = [
            "id", "category", "category_display", "summary", "differs_from_base", "bos_reason",
            "recorded_by", "created_at",
        ]

    def get_recorded_by(self, obj):
        return user_brief(obj.recorded_by)


class UniversityRequirementSerializer(serializers.ModelSerializer):
    recorded_by = serializers.SerializerMethodField()
    category_display = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = UniversityRequirement
        fields = [
            "id", "category", "category_display", "title", "body", "recorded_by",
            "created_at", "updated_at",
        ]

    def get_recorded_by(self, obj):
        return user_brief(obj.recorded_by)


class DeliveryFeedbackSerializer(serializers.ModelSerializer):
    reported_by = serializers.SerializerMethodField()
    owner = serializers.SerializerMethodField()
    channel_display = serializers.CharField(source="get_channel_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    rollout = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryFeedback
        fields = [
            "id", "rollout", "channel", "channel_display", "body", "zoho_ticket_url",
            "status", "status_display", "owner", "reported_by", "created_at",
        ]

    def get_reported_by(self, obj):
        return user_brief(obj.reported_by)

    def get_owner(self, obj):
        return user_brief(obj.owner)

    def get_rollout(self, obj):
        r = obj.rollout
        scope = r.semester_label or (r.term.code if r.term_id else "")
        return {
            "id": r.pk,
            "label": f"{r.course.code} · {r.university.code} · {scope}",
            "university": {"id": r.university_id, "code": r.university.code, "name": r.university.name},
            "course": {"id": r.course_id, "code": r.course.code, "title": r.course.title},
            "term": {"id": r.term_id, "code": r.term.code} if r.term_id else None,
            "batch": (
                {"id": r.batch_id, "name": r.batch.name, "display_name": r.batch.display_name}
                if r.batch_id else None
            ),
            "semester_number": r.semester_number,
            "semester_label": r.semester_label,
        }


class RolloutDetailSerializer(RolloutListSerializer):
    approved_by = serializers.SerializerMethodField()
    raised_by = serializers.SerializerMethodField()
    released_version = serializers.SerializerMethodField()
    available_actions = serializers.SerializerMethodField()
    versions = serializers.SerializerMethodField()
    requests = serializers.SerializerMethodField()
    deviations = serializers.SerializerMethodField()
    content_stage_note = serializers.SerializerMethodField()
    slot_feasibility = serializers.SerializerMethodField()

    class Meta(RolloutListSerializer.Meta):
        fields = RolloutListSerializer.Meta.fields + [
            "approved_by", "approval_note", "approval_on_behalf_of", "raised_by",
            "released_version", "available_actions", "versions", "requests", "deviations",
            "content_stage_note", "slot_feasibility",
        ]

    def get_deviations(self, obj) -> list[dict]:
        if _is_university(self.context):
            return []
        return RolloutDeviationSerializer(obj.deviations.all(), many=True).data

    def get_slot_feasibility(self, obj) -> dict | None:
        if _is_university(self.context):
            return None
        calendar = UniversityTermCalendar.objects.filter(
            university_id=obj.university_id, term_id=obj.term_id
        ).first()
        result = compute_slot_feasibility(
            calendar=calendar, course=obj.course, rollout=obj, holidays=holidays()
        )
        return {
            "status": result.status,
            "status_display": result.status_display,
            "missing": list(result.missing),
            "raw_working_days": result.raw_working_days,
            "net_teaching_days": result.net_teaching_days,
            "teaching_days_per_week": result.teaching_days_per_week,
            "teaching_weeks": result.teaching_weeks,
            "ltp": {
                "lecture": result.effective_ltp.lecture,
                "tutorial": result.effective_ltp.tutorial,
                "practice": result.effective_ltp.practice,
                "weekly_total": result.effective_ltp.weekly_total,
                "source": result.effective_ltp.source,
                "credits": obj.course.credits,
                "course_default": {
                    "lecture": obj.course.lecture_classes_per_week,
                    "tutorial": obj.course.tutorial_classes_per_week,
                    "practice": obj.course.practice_classes_per_week,
                },
            },
            "base_available_slots": result.base_available_slots,
            "buffer_slots": result.buffer_slots,
            "total_available_slots": result.total_available_slots,
            "required_slots": result.required_slots,
            "delta": result.delta,
            "calendar_id": str(calendar.pk) if calendar else None,
        }

    def get_content_stage_note(self, obj) -> dict | None:
        if obj.status != RolloutStatus.WITH_CONTENT_TEAM:
            return None
        latest = (obj.audit_logs.filter(event_type__in=CONTENT_STAGE_EVENTS)
                  .select_related("actor").order_by("-created_at").first())
        note = latest and latest.after_data.get("note")
        if not note:
            return None
        return {"note": note, "by": user_brief(latest.actor), "at": latest.created_at}

    def get_requests(self, obj) -> list[dict]:
        """Every round of changes asked for, newest first.

        A university round stays open until CSI sends a revision; a CSI Head round until the
        coordinator resubmits; a CSI round to the content team until they submit the Prod
        Sequence; a Program Ops return until CSI hands back to Program Ops. Universities see
        only their own rounds, and a revision waiting for the Head still counts as open for them.
        """
        logs = (AuditLog.objects.filter(rollout=obj, event_type__startswith="status_changed:")
                .select_related("actor__profile").order_by("created_at"))
        edits_by_round = defaultdict(list)
        for edit in obj.requested_edits.select_related(
            "done_by__profile", "addressed_in_version__course",
        ):
            edits_by_round[str(edit.request_log_id)].append(edit)
        rounds = []
        for log in logs:
            action = log.event_type.split(":", 1)[1]
            if action in REQUESTED_BY:
                rounds.append({
                    "id": str(log.pk),
                    "requested_by": REQUESTED_BY[action],
                    "about": "document",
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
                if round_["requested_by"] == "csi_team":
                    if log.to_status == RolloutStatus.CSI_SEQUENCE_REVIEW:
                        round_.update(state="addressed", addressed_at=log.created_at)
                    continue
                if round_["requested_by"] == "program_ops":
                    if log.to_status == RolloutStatus.WITH_PROGRAM_OPS:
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
            round_["edits"] = [
                _edit_brief(edit, show_progress, obj.university.code) for edit in round_["edits"]
            ]
        return rounds[::-1]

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
            if released is None:
                return []
            if released.is_base:
                return CourseVersionSerializer([released], many=True,
                                               context=self.context).data
            own = own.filter(version_number__lte=released.version_number)
            return CourseVersionSerializer(own, many=True, context=self.context).data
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
    university_code = serializers.SerializerMethodField()
    course_code = serializers.SerializerMethodField()
    term_code = serializers.SerializerMethodField()
    batch_name = serializers.SerializerMethodField()
    semester_number = serializers.SerializerMethodField()
    semester_label = serializers.SerializerMethodField()
    actor = serializers.SerializerMethodField()
    on_behalf_of = serializers.CharField()
    event_type = serializers.SerializerMethodField()
    from_status = serializers.SerializerMethodField()
    to_status = serializers.CharField()
    before_data = serializers.SerializerMethodField()
    after_data = serializers.SerializerMethodField()
    duration_in_previous_status_sec = serializers.IntegerField()
    created_at = serializers.DateTimeField()

    def get_university_code(self, obj) -> str | None:
        return obj.rollout.university.code if obj.rollout_id else None

    def get_course_code(self, obj) -> str | None:
        if obj.rollout_id:
            return obj.rollout.course.code
        return obj.course.code if obj.course_id else None

    def get_term_code(self, obj) -> str | None:
        return obj.rollout.term.code if obj.rollout_id and obj.rollout.term_id else None

    def get_batch_name(self, obj) -> str | None:
        return obj.rollout.batch.display_name if obj.rollout_id and obj.rollout.batch_id else None

    def get_semester_number(self, obj) -> int | None:
        return obj.rollout.semester_number if obj.rollout_id else None

    def get_semester_label(self, obj) -> str | None:
        return obj.rollout.semester_label if obj.rollout_id else None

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
