"""Request payload validation. Ids are resolved against scoped querysets in the views."""

from decimal import Decimal

from rest_framework import serializers

from adaptation.constants.enums import (
    ApprovalDecision,
    ApprovalType,
    CommunicationChannel,
    CommunicationEntryType,
    Priority,
    RequestSource,
    RequestType,
    ValidationOutcome,
    Visibility,
)

HOURS = {"max_digits": 7, "decimal_places": 2, "min_value": Decimal("0")}


class LoginInput(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


class CourseInput(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True)
    base_content_hours = serializers.DecimalField(required=False, **HOURS)
    modules_json = serializers.JSONField(required=False)
    program_id = serializers.UUIDField(required=False)


class BaseVersionInput(serializers.Serializer):
    version_label = serializers.CharField(max_length=40)
    publish = serializers.BooleanField(default=False)
    artifact_url = serializers.URLField(required=False, allow_blank=True, default="")
    artifact_file = serializers.FileField(required=False, allow_null=True)
    content_hours = serializers.DecimalField(required=False, default=0, **HOURS)
    self_learning_hours = serializers.DecimalField(required=False, default=0, **HOURS)
    changelog = serializers.CharField(required=False, allow_blank=True, default="")
    parent_version_id = serializers.UUIDField(required=False, allow_null=True)


class AdaptedVersionInput(BaseVersionInput):
    publish = None
    parent_version_id = None
    is_deviation_from_base = serializers.BooleanField(default=False)
    deviation_summary = serializers.CharField(required=False, allow_blank=True, default="")
    resolves_change_request_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )


class ShareBaseVersionInput(serializers.Serializer):
    base_version_id = serializers.UUIDField()
    term_id = serializers.UUIDField()
    university_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    coordinator_id = serializers.IntegerField(required=False, allow_null=True)


class TransitionInput(serializers.Serializer):
    action = serializers.CharField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")
    resolved_in_version_id = serializers.UUIDField(required=False, allow_null=True)


class RolloutUpdateInput(serializers.Serializer):
    coordinator_id = serializers.IntegerField(required=False, allow_null=True)
    checklist_syllabus_aligned = serializers.BooleanField(required=False)
    checklist_changes_implemented = serializers.BooleanField(required=False)
    checklist_approvals_received = serializers.BooleanField(required=False)
    checklist_course_links_available = serializers.BooleanField(required=False)
    course_links_json = serializers.ListField(
        child=serializers.DictField(), required=False
    )

    def validate_course_links_json(self, value):
        for link in value:
            if not str(link.get("url", "")).strip():
                raise serializers.ValidationError("Every course link needs a url.")
        return value


class ApprovalInput(serializers.Serializer):
    approval_type = serializers.ChoiceField(choices=ApprovalType.choices)
    decision = serializers.ChoiceField(choices=ApprovalDecision.choices)
    course_version_id = serializers.UUIDField(required=False, allow_null=True)
    approver_contact_id = serializers.UUIDField(required=False, allow_null=True)
    approver_name = serializers.CharField(required=False, allow_blank=True, default="")
    decided_at = serializers.DateTimeField(required=False, allow_null=True)
    evidence_url = serializers.URLField(required=False, allow_blank=True, default="")
    evidence_file = serializers.FileField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")


class ChangeRequestInput(serializers.Serializer):
    rollout_id = serializers.UUIDField()
    request_type = serializers.ChoiceField(choices=RequestType.choices)
    description = serializers.CharField()
    target_module_or_topic = serializers.CharField(required=False, allow_blank=True, default="")
    source = serializers.ChoiceField(choices=RequestSource.choices, required=False)
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)
    current_hours = serializers.DecimalField(required=False, allow_null=True, **HOURS)
    proposed_hours = serializers.DecimalField(required=False, allow_null=True, **HOURS)
    proposed_classroom_hours = serializers.DecimalField(required=False, allow_null=True, **HOURS)
    proposed_self_learning_hours = serializers.DecimalField(required=False, allow_null=True,
                                                            **HOURS)
    owner_id = serializers.IntegerField(required=False, allow_null=True)
    assigned_content_id = serializers.IntegerField(required=False, allow_null=True)
    involved_team_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    due_date = serializers.DateField(required=False, allow_null=True)
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")


class ChangeRequestUpdateInput(serializers.Serializer):
    owner_id = serializers.IntegerField(required=False, allow_null=True)
    assigned_content_id = serializers.IntegerField(required=False, allow_null=True)
    involved_team_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    due_date = serializers.DateField(required=False, allow_null=True)
    target_module_or_topic = serializers.CharField(required=False, allow_blank=True)


class CommunicationInput(serializers.Serializer):
    rollout_id = serializers.UUIDField(required=False, allow_null=True)
    change_request_id = serializers.UUIDField(required=False, allow_null=True)
    entry_type = serializers.ChoiceField(choices=CommunicationEntryType.choices,
                                         default=CommunicationEntryType.COMMENT)
    channel = serializers.ChoiceField(choices=CommunicationChannel.choices,
                                      default=CommunicationChannel.PLATFORM)
    visibility = serializers.ChoiceField(choices=Visibility.choices, required=False)
    body = serializers.CharField()
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)
    participants_text = serializers.CharField(required=False, allow_blank=True, default="")
    contact_ids = serializers.ListField(child=serializers.UUIDField(), required=False,
                                        default=list)
    attachment_file = serializers.FileField(required=False, allow_null=True)
    attachment_url = serializers.URLField(required=False, allow_blank=True, default="")
    external_id = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if not attrs.get("rollout_id") and not attrs.get("change_request_id"):
            raise serializers.ValidationError("Provide rollout_id or change_request_id.")
        return attrs


class ValidationInput(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=ValidationOutcome.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    is_non_syllabus_fix = serializers.BooleanField(default=False)
    campus_id = serializers.UUIDField(required=False, allow_null=True)


class SlotInput(serializers.Serializer):
    university_id = serializers.UUIDField()
    course_id = serializers.UUIDField()
    term_id = serializers.UUIDField()
    allotted_hours = serializers.DecimalField(**HOURS)
    content_hours = serializers.DecimalField(required=False, **HOURS)
    self_learning_hours = serializers.DecimalField(required=False, **HOURS)
    notes = serializers.CharField(required=False, allow_blank=True)


class SlotUpdateInput(serializers.Serializer):
    allotted_hours = serializers.DecimalField(required=False, **HOURS)
    content_hours = serializers.DecimalField(required=False, **HOURS)
    self_learning_hours = serializers.DecimalField(required=False, **HOURS)
    notes = serializers.CharField(required=False, allow_blank=True)
