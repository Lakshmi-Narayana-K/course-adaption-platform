from django.db.models import Count, Q
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from adaptation.api_support.base import (
    ActorAPIView,
    get_coordinator_or_404,
    get_scoped_list_or_404,
    get_scoped_or_404,
    query_list,
)
from adaptation.constants.enums import TERMINAL_REQUEST_STATUSES
from adaptation.interactors import courses as course_interactors
from adaptation.interactors import rollouts as rollout_interactors
from adaptation.presenters.inputs import (
    RolloutUpdateInput,
    ShareCourseInput,
    TransitionInput,
    VersionInput,
)
from adaptation.presenters.serializers import (
    CourseVersionSerializer,
    RolloutDetailSerializer,
    RolloutListSerializer,
)
from adaptation.storages import scoped_queries


def _annotated_rollouts(actor):
    return scoped_queries.rollouts(actor).annotate(
        open_request_count=Count(
            "change_requests", filter=~Q(change_requests__status__in=TERMINAL_REQUEST_STATUSES)
        )
    )


class RolloutListView(ActorAPIView):
    def get(self, request):
        rollouts = _annotated_rollouts(self.actor)
        filters = {
            "university_id__in": query_list(request, "university"),
            "course_id__in": query_list(request, "course"),
            "term_id__in": query_list(request, "term"),
            "status__in": query_list(request, "status"),
        }
        rollouts = rollouts.filter(**{key: value for key, value in filters.items() if value})
        if request.query_params.get("coordinator") == "me":
            rollouts = rollouts.filter(coordinator=request.user)
        return Response(RolloutListSerializer(rollouts, many=True, context=self.context()).data)

    def post(self, request):
        """Share a course's latest base version with one or more universities for a term."""
        payload = ShareCourseInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        created = rollout_interactors.share_course(
            self.actor,
            course=get_scoped_or_404(scoped_queries.courses(self.actor), data["course_id"]),
            term=get_scoped_or_404(scoped_queries.terms(self.actor), data["term_id"]),
            universities=get_scoped_list_or_404(scoped_queries.universities(self.actor),
                                                data["university_ids"]),
            coordinator=get_coordinator_or_404(data.get("coordinator_id")),
        )
        return Response(RolloutListSerializer(created, many=True, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class RolloutDetailView(ActorAPIView):
    def get(self, request, pk):
        rollout = get_scoped_or_404(_annotated_rollouts(self.actor), pk)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)

    def patch(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = RolloutUpdateInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        if "coordinator_id" in data:
            data["coordinator"] = get_coordinator_or_404(data.pop("coordinator_id"))
        rollout = rollout_interactors.update_rollout(self.actor, rollout, data)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutTransitionView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = TransitionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        rollout = rollout_interactors.transition_rollout(
            self.actor, rollout, action=data["action"], note=data["reason"],
            on_behalf_of=data["on_behalf_of"],
        )
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutVersionListView(ActorAPIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = VersionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        version = course_interactors.upload_rollout_version(
            self.actor, rollout, **payload.validated_data
        )
        return Response(CourseVersionSerializer(version, context=self.context()).data,
                        status=status.HTTP_201_CREATED)
