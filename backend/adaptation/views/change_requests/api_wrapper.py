from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import (
    ActorAPIView,
    get_internal_user_or_404,
    get_scoped_list_or_404,
    get_scoped_or_404,
    query_list,
)
from adaptation.constants.enums import TERMINAL_REQUEST_STATUSES
from adaptation.interactors import change_requests as cr_interactors
from adaptation.interactors.common import sla_snapshot
from adaptation.models import Team
from adaptation.presenters.inputs import (
    ChangeRequestInput,
    ChangeRequestUpdateInput,
    TransitionInput,
)
from adaptation.presenters.serializers import ChangeRequestSerializer
from adaptation.storages import scoped_queries

LIST_FILTERS = {
    "status": "status__in",
    "university": "university_id__in",
    "course": "course_id__in",
    "term": "term_id__in",
    "request_type": "request_type__in",
    "source": "source__in",
    "priority": "priority__in",
    "team": "involved_teams__code__in",
    "rollout": "rollout_id__in",
}


def _resolve_people_and_teams(data: dict) -> dict:
    if "owner_id" in data:
        data["owner"] = get_internal_user_or_404(data.pop("owner_id"))
    if "assigned_content_id" in data:
        data["assigned_content"] = get_internal_user_or_404(data.pop("assigned_content_id"))
    if "involved_team_ids" in data:
        data["involved_teams"] = get_scoped_list_or_404(Team.objects.filter(is_active=True),
                                                        data.pop("involved_team_ids"))
    return data


class ChangeRequestListView(ActorAPIView):
    def get(self, request):
        params = request.query_params
        queryset = scoped_queries.change_requests(self.actor)
        for param, lookup in LIST_FILTERS.items():
            values = query_list(request, param)
            if values:
                queryset = queryset.filter(**{lookup: values})
        if params.get("owner") == "me":
            queryset = queryset.filter(owner=request.user)
        elif params.get("owner"):
            queryset = queryset.filter(owner_id=params["owner"])
        if params.get("assigned_content") == "me":
            queryset = queryset.filter(assigned_content=request.user)
        if params.get("open") == "true":
            queryset = queryset.exclude(status__in=TERMINAL_REQUEST_STATUSES)
        if params.get("search"):
            term = params["search"]
            queryset = queryset.filter(
                Q(reference_code__icontains=term)
                | Q(description__icontains=term)
                | Q(target_module_or_topic__icontains=term)
            )
        requests = list(queryset.distinct())

        sla_filter = query_list(request, "sla_status")
        if sla_filter:
            now = timezone.now()
            requests = [cr for cr in requests if sla_snapshot(cr, now).status in sla_filter]
        return Response(ChangeRequestSerializer(requests, many=True, context=self.context()).data)

    def post(self, request):
        payload = ChangeRequestInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = _resolve_people_and_teams(dict(payload.validated_data))
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), data.pop("rollout_id"))
        change_request = cr_interactors.create_change_request(self.actor, rollout=rollout, **data)
        return Response(ChangeRequestSerializer(change_request, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class ChangeRequestDetailView(ActorAPIView):
    def get(self, request, pk):
        change_request = get_scoped_or_404(scoped_queries.change_requests(self.actor), pk)
        return Response(ChangeRequestSerializer(change_request, context=self.context()).data)

    def patch(self, request, pk):
        change_request = get_scoped_or_404(scoped_queries.change_requests(self.actor), pk)
        payload = ChangeRequestUpdateInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = _resolve_people_and_teams(dict(payload.validated_data))
        change_request = cr_interactors.update_change_request(self.actor, change_request, data)
        return Response(ChangeRequestSerializer(change_request, context=self.context()).data)


class ChangeRequestTransitionView(ActorAPIView):
    def post(self, request, pk):
        change_request = get_scoped_or_404(scoped_queries.change_requests(self.actor), pk)
        payload = TransitionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        change_request = cr_interactors.transition_change_request(
            self.actor,
            change_request,
            action=data["action"],
            reason=data["reason"],
            on_behalf_of=data["on_behalf_of"],
            resolved_in_version=get_scoped_or_404(
                scoped_queries.course_versions(self.actor), data.get("resolved_in_version_id")
            ),
        )
        return Response(ChangeRequestSerializer(change_request, context=self.context()).data)
