"""Request payload validation. Ids are resolved against scoped querysets in the views."""

from rest_framework import serializers

from adaptation.constants.enums import (
    CommunicationChannel,
    CommunicationEntryType,
    ContentStage,
    InitiatedBySide,
)


class LoginInput(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


class CourseInput(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True)
    program_id = serializers.UUIDField(required=False)
    credits = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=20)
    lecture_classes_per_week = serializers.IntegerField(required=False, min_value=0, max_value=20)
    tutorial_classes_per_week = serializers.IntegerField(required=False, min_value=0, max_value=20)
    practice_classes_per_week = serializers.IntegerField(required=False, min_value=0, max_value=20)


class CourseUpdateInput(CourseInput):
    ask_csi_head = serializers.BooleanField(required=False, default=False)


class VersionInput(serializers.Serializer):
    artifact_url = serializers.URLField(required=False, allow_blank=True, default="")
    artifact_file = serializers.FileField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class BaseVersionInput(VersionInput):
    ask_csi_head = serializers.BooleanField(required=False, default=False)


class ReviewInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "request_changes"])
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class SemesterInput(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    program_id = serializers.UUIDField(required=False)


class RequestAdaptationInput(serializers.Serializer):
    course_id = serializers.UUIDField()
    term_id = serializers.UUIDField()
    note = serializers.CharField(required=False, allow_blank=True, default="")
    is_tentative = serializers.BooleanField(required=False, default=False)


class DeclineAdaptationInput(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class UniversityRequirementInput(serializers.Serializer):
    category = serializers.CharField()
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()


class RolloutDeviationInput(serializers.Serializer):
    category = serializers.CharField()
    summary = serializers.CharField(max_length=255)
    differs_from_base = serializers.CharField()
    bos_reason = serializers.CharField(required=False, allow_blank=True, default="")


class RolloutDeviationUpdateInput(serializers.Serializer):
    category = serializers.CharField(required=False)
    summary = serializers.CharField(max_length=255, required=False)
    differs_from_base = serializers.CharField(required=False)
    bos_reason = serializers.CharField(required=False, allow_blank=True)


class DeliveryFeedbackInput(serializers.Serializer):
    rollout_id = serializers.UUIDField()
    channel = serializers.CharField()
    body = serializers.CharField()
    zoho_ticket_url = serializers.URLField(required=False, allow_blank=True, default="", max_length=1000)


class DeliveryFeedbackUpdateInput(serializers.Serializer):
    status = serializers.CharField(required=False)
    owner_id = serializers.IntegerField(required=False, allow_null=True)


class RaiseForApprovalInput(serializers.Serializer):
    course_id = serializers.UUIDField()
    term_id = serializers.UUIDField()
    university_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    coordinator_id = serializers.IntegerField(required=False, allow_null=True)
    ask_csi_head = serializers.BooleanField(required=False, default=False)
    is_tentative = serializers.BooleanField(required=False, default=False)
    initiated_by_side = serializers.ChoiceField(
        choices=InitiatedBySide.choices, required=False, default=InitiatedBySide.CSI,
    )
    start_in_prep = serializers.BooleanField(required=False, default=False)


class EditsInput(serializers.Serializer):
    edits = serializers.ListField(child=serializers.CharField(allow_blank=True), allow_empty=False)


class RequestedEditInput(serializers.Serializer):
    done = serializers.BooleanField()
    addressed_in_version_id = serializers.UUIDField(required=False, allow_null=True)


class TransitionInput(serializers.Serializer):
    action = serializers.CharField()
    edits = serializers.ListField(child=serializers.CharField(allow_blank=True), required=False,
                                  default=list)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")
    content_team_id = serializers.UUIDField(required=False, allow_null=True)
    approval_reference_url = serializers.URLField(required=False, allow_blank=True, default="",
                                                  max_length=1000)
    bos_meeting_date = serializers.DateField(required=False, allow_null=True)
    bos_resolution_reference = serializers.CharField(required=False, allow_blank=True, default="",
                                                     max_length=120)
    bos_minutes_url = serializers.URLField(required=False, allow_blank=True, default="",
                                           max_length=1000)
    learning_portal_url = serializers.URLField(required=False, allow_blank=True, default="",
                                               max_length=1000)
    prod_sequence_url = serializers.URLField(required=False, allow_blank=True, default="",
                                             max_length=1000)
    estimated_slots_required = serializers.IntegerField(required=False, allow_null=True,
                                                        min_value=1, max_value=500)
    resend_same_version = serializers.BooleanField(required=False, default=False)
    available_slots_note = serializers.CharField(required=False, allow_blank=True, default="",
                                                 max_length=255)
    teachos_reference = serializers.CharField(required=False, allow_blank=True, default="",
                                              max_length=255)


class ContentStageInput(serializers.Serializer):
    stage = serializers.ChoiceField(choices=ContentStage.choices)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class BulkTransitionInput(serializers.Serializer):
    rollout_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    action = serializers.CharField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class RolloutUpdateInput(serializers.Serializer):
    coordinator_id = serializers.IntegerField(required=False, allow_null=True)
    is_tentative = serializers.BooleanField(required=False)
    approval_reference_url = serializers.URLField(required=False, allow_blank=True, max_length=1000)
    learning_portal_url = serializers.URLField(required=False, allow_blank=True, max_length=1000)
    prod_sequence_url = serializers.URLField(required=False, allow_blank=True, max_length=1000)
    estimated_slots_required = serializers.IntegerField(required=False, allow_null=True,
                                                        min_value=1, max_value=500)
    lecture_classes_per_week = serializers.IntegerField(required=False, allow_null=True,
                                                        min_value=0, max_value=20)
    tutorial_classes_per_week = serializers.IntegerField(required=False, allow_null=True,
                                                         min_value=0, max_value=20)
    practice_classes_per_week = serializers.IntegerField(required=False, allow_null=True,
                                                         min_value=0, max_value=20)
    available_slots_note = serializers.CharField(required=False, allow_blank=True, max_length=255)
    teachos_reference = serializers.CharField(required=False, allow_blank=True, max_length=255)


class TermCalendarInput(serializers.Serializer):
    university_id = serializers.UUIDField()
    term_id = serializers.UUIDField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    teaching_days_per_week = serializers.IntegerField(required=False, default=5,
                                                      min_value=1, max_value=6)
    exam_prep_days = serializers.IntegerField(required=False, default=0,
                                              min_value=0, max_value=120)
    excluded_days = serializers.IntegerField(required=False, default=0,
                                             min_value=0, max_value=120)
    buffer_slots = serializers.IntegerField(required=False, default=0, min_value=0, max_value=100)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class SlotPlanningInput(serializers.Serializer):
    estimated_slots_required = serializers.IntegerField(required=False, allow_null=True,
                                                        min_value=1, max_value=500)
    lecture_classes_per_week = serializers.IntegerField(required=False, allow_null=True,
                                                        min_value=0, max_value=20)
    tutorial_classes_per_week = serializers.IntegerField(required=False, allow_null=True,
                                                         min_value=0, max_value=20)
    practice_classes_per_week = serializers.IntegerField(required=False, allow_null=True,
                                                         min_value=0, max_value=20)
    available_slots_note = serializers.CharField(required=False, allow_blank=True, max_length=255)


class CommunicationInput(serializers.Serializer):
    rollout_id = serializers.UUIDField(required=False, allow_null=True)
    course_id = serializers.UUIDField(required=False, allow_null=True)
    entry_type = serializers.ChoiceField(choices=CommunicationEntryType.choices,
                                         default=CommunicationEntryType.COMMENT)
    channel = serializers.ChoiceField(choices=CommunicationChannel.choices,
                                      default=CommunicationChannel.PLATFORM)
    body = serializers.CharField()
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)
    participants_text = serializers.CharField(required=False, allow_blank=True, default="")
    contact_ids = serializers.ListField(child=serializers.UUIDField(), required=False,
                                        default=list)
    attachment_file = serializers.FileField(required=False, allow_null=True)
    attachment_url = serializers.URLField(required=False, allow_blank=True, default="")
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if not attrs.get("rollout_id") and not attrs.get("course_id"):
            raise serializers.ValidationError("Provide rollout_id or course_id.")
        return attrs


class PortalUserRoleInput(serializers.Serializer):
    role = serializers.CharField(max_length=30)


class ArchiveCourseByCodeInput(serializers.Serializer):
    code = serializers.CharField(max_length=40)


class UniversityCoordinatorInput(serializers.Serializer):
    default_coordinator_id = serializers.IntegerField()
