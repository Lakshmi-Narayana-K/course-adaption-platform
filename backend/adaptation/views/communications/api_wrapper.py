from django.http import Http404
from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import (
    ActorAPIView,
    get_scoped_list_or_404,
    get_scoped_or_404,
    query_list,
)
from adaptation.constants.enums import Visibility
from adaptation.interactors.communications import post_communication
from adaptation.presenters.inputs import CommunicationInput
from adaptation.presenters.serializers import AuditLogSerializer, CommunicationSerializer
from adaptation.storages import scoped_queries
from adaptation.storages.artifact_storage import ArtifactStorageService


class CommunicationListView(ActorAPIView):
    def get(self, request):
        entries = scoped_queries.communications(self.actor)
        params = request.query_params
        if params.get("change_request"):
            entries = entries.filter(change_request_id=params["change_request"])
        if params.get("rollout"):
            entries = entries.filter(rollout_id=params["rollout"])
            if params.get("rollout_only") == "true":
                entries = entries.filter(change_request__isnull=True)
        for param in ("entry_type", "channel", "visibility"):
            values = query_list(request, param)
            if values:
                entries = entries.filter(**{f"{param}__in": values})
        return Response(CommunicationSerializer(entries, many=True, context=self.context()).data)

    def post(self, request):
        payload = CommunicationInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        change_request = get_scoped_or_404(scoped_queries.change_requests(self.actor),
                                           data.pop("change_request_id", None))
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor),
                                    data.pop("rollout_id", None))
        contacts = get_scoped_list_or_404(scoped_queries.contacts(self.actor),
                                          data.pop("contact_ids"))
        default_visibility = (
            Visibility.EXTERNAL if self.actor.is_university_scoped else Visibility.INTERNAL
        )
        data["visibility"] = data.get("visibility") or default_visibility
        entry = post_communication(
            self.actor, rollout=rollout, change_request=change_request, contacts=contacts, **data
        )
        return Response(CommunicationSerializer(entry, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class CommunicationAttachmentView(ActorAPIView):
    def get(self, request, pk):
        entry = get_scoped_or_404(scoped_queries.communications(self.actor), pk)
        if not entry.attachment_file:
            raise Http404
        return ArtifactStorageService.stream(entry.attachment_file,
                                             entry.attachment_name or "attachment")


class AuditLogListView(ActorAPIView):
    def get(self, request):
        logs = scoped_queries.audit_logs(self.actor)
        params = request.query_params
        if params.get("change_request"):
            logs = logs.filter(change_request_id=params["change_request"])
        if params.get("rollout"):
            logs = logs.filter(rollout_id=params["rollout"])
            if params.get("rollout_only") == "true":
                logs = logs.filter(change_request__isnull=True)
        entity_types = query_list(request, "entity_type")
        if entity_types:
            logs = logs.filter(entity_type__in=entity_types)
        return Response(AuditLogSerializer(logs, many=True, context=self.context()).data)
