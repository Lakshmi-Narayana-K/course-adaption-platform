"""Request payload validation. Ids are resolved against scoped querysets in the views."""

from rest_framework import serializers

from adaptation.constants.enums import (
    CommunicationChannel,
    CommunicationEntryType,
    Priority,
    RequestType,
    Visibility,
)


class LoginInput(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


class CourseInput(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True)
    program_id = serializers.UUIDField(required=False)


class VersionInput(serializers.Serializer):
    artifact_url = serializers.URLField(required=False, allow_blank=True, default="")
    artifact_file = serializers.FileField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class ShareCourseInput(serializers.Serializer):
    course_id = serializers.UUIDField()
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


class ChangeRequestInput(serializers.Serializer):
    rollout_id = serializers.UUIDField()
    request_type = serializers.ChoiceField(choices=RequestType.choices)
    description = serializers.CharField()
    target_module_or_topic = serializers.CharField(required=False, allow_blank=True, default="")
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)
    owner_id = serializers.IntegerField(required=False, allow_null=True)
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")


class ChangeRequestUpdateInput(serializers.Serializer):
    owner_id = serializers.IntegerField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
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
    on_behalf_of = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if not attrs.get("rollout_id") and not attrs.get("change_request_id"):
            raise serializers.ValidationError("Provide rollout_id or change_request_id.")
        return attrs
