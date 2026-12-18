from django.db.models import Q
from django.http import Http404
from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import (
    ActorAPIView,
    get_scoped_list_or_404,
    get_scoped_or_404,
    query_list,
)
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.interactors.communications import post_communication
from adaptation.presenters.inputs import CommunicationInput
from adaptation.presenters.serializers import AuditLogSerializer, CommunicationSerializer
from adaptation.storages import scoped_queries
from adaptation.storages.artifact_storage import ArtifactStorageService


class CommunicationListView(ActorAPIView):
    def get(self, request):
        entries = scoped_queries.communications(self.actor)
        params = request.query_params
        if params.get("rollout"):
            entries = entries.filter(rollout_id=params["rollout"])
        if params.get("course"):
            entries = entries.filter(course_id=params["course"], rollout__isnull=True)
        for param in ("entry_type", "channel", "visibility"):
            values = query_list(request, param)
            if values:
                entries = entries.filter(**{f"{param}__in": values})
        return Response(CommunicationSerializer(entries, many=True, context=self.context()).data)

    def post(self, request):
        payload = CommunicationInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        course = get_scoped_or_404(scoped_queries.courses(self.actor),
                                   data.pop("course_id", None))
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor),
                                    data.pop("rollout_id", None))
        contacts = get_scoped_list_or_404(scoped_queries.contacts(self.actor),
                                          data.pop("contact_ids"))
        entry = post_communication(
            self.actor, rollout=rollout, course=course, contacts=contacts, **data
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
        rollout_scoped = bool(params.get("rollout"))
        course_activity_scoped = (
            bool(params.get("course")) and params.get("include_rollouts") != "true"
        )
        if not rollout_scoped and not course_activity_scoped:
            policy.require(self.actor, Permission.VIEW_DASHBOARD)
        if params.get("rollout"):
            logs = logs.filter(rollout_id=params["rollout"])
        if params.get("course"):
            if params.get("include_rollouts") == "true":
                logs = logs.filter(
                    Q(course_id=params["course"]) | Q(rollout__course_id=params["course"])
                )
            else:
                logs = logs.filter(course_id=params["course"], rollout__isnull=True)
        if university_ids := query_list(request, "university"):
            logs = logs.filter(rollout__university_id__in=university_ids)
        if batch_ids := query_list(request, "batch"):
            logs = logs.filter(rollout__batch_id__in=batch_ids)
        if sem := params.get("semester_number"):
            if sem.isdigit():
                logs = logs.filter(rollout__semester_number=int(sem))
        if actor_ids := query_list(request, "actor"):
            logs = logs.filter(actor_id__in=actor_ids)
        if event_types := query_list(request, "event_type"):
            logs = logs.filter(event_type__in=event_types)
        entity_types = query_list(request, "entity_type")
        if entity_types:
            logs = logs.filter(entity_type__in=entity_types)
        if params.get("order") == "desc":
            logs = logs.order_by("-created_at")
        if raw_limit := params.get("limit"):
            try:
                limit = max(1, min(500, int(raw_limit)))
                logs = logs[:limit]
            except ValueError:
                pass
        return Response(AuditLogSerializer(logs, many=True, context=self.context()).data)
