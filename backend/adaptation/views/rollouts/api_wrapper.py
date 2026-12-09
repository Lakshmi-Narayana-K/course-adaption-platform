from django.db.models import Count, Q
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
from adaptation.interactors import courses as course_interactors
from adaptation.interactors import rollouts as rollout_interactors
from adaptation.interactors.validations import submit_validation
from adaptation.presenters.inputs import (
    AdaptedVersionInput,
    ApprovalInput,
    RolloutUpdateInput,
    ShareBaseVersionInput,
    TransitionInput,
    ValidationInput,
)
from adaptation.presenters.serializers import (
    ApprovalSerializer,
    CourseVersionSerializer,
    RolloutDetailSerializer,
    RolloutListSerializer,
    ValidationFeedbackSerializer,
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
        """Share a published base version with one or more universities for a term."""
        payload = ShareBaseVersionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        created = rollout_interactors.share_base_version(
            self.actor,
            base_version=get_scoped_or_404(scoped_queries.course_versions(self.actor),
                                           data["base_version_id"]),
            term=get_scoped_or_404(scoped_queries.terms(self.actor), data["term_id"]),
            universities=get_scoped_list_or_404(scoped_queries.universities(self.actor),
                                                data["university_ids"]),
            coordinator=get_internal_user_or_404(data.get("coordinator_id")),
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
            data["coordinator"] = get_internal_user_or_404(data.pop("coordinator_id"))
        rollout = rollout_interactors.update_rollout(self.actor, rollout, data)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutTransitionView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = TransitionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        rollout = rollout_interactors.transition_rollout(
            self.actor, rollout, action=data["action"], reason=data["reason"],
            on_behalf_of=data["on_behalf_of"],
        )
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutApprovalListView(ActorAPIView):
    def get(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        approvals = scoped_queries.approvals(self.actor).filter(rollout=rollout)
        return Response(ApprovalSerializer(approvals, many=True, context=self.context()).data)

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = ApprovalInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        approval = rollout_interactors.record_approval(
            self.actor,
            rollout,
            course_version=get_scoped_or_404(scoped_queries.course_versions(self.actor),
                                             data.pop("course_version_id", None)),
            approver_contact=get_scoped_or_404(scoped_queries.contacts(self.actor),
                                               data.pop("approver_contact_id", None)),
            **data,
        )
        return Response(ApprovalSerializer(approval, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class RolloutVersionListView(ActorAPIView):
    def get(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        versions = scoped_queries.course_versions(self.actor).filter(
            Q(pk=rollout.base_version_id)
            | Q(course_id=rollout.course_id, university_id=rollout.university_id,
                term_id=rollout.term_id)
        )
        return Response(CourseVersionSerializer(versions, many=True, context=self.context()).data)

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = AdaptedVersionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        resolves = get_scoped_list_or_404(scoped_queries.change_requests(self.actor),
                                          data.pop("resolves_change_request_ids"))
        version = course_interactors.create_adapted_version(
            self.actor, rollout, resolves_change_requests=resolves, **data
        )
        return Response(CourseVersionSerializer(version, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class RolloutValidationListView(ActorAPIView):
    def get(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        feedbacks = scoped_queries.validation_feedbacks(self.actor).filter(rollout=rollout)
        return Response(ValidationFeedbackSerializer(feedbacks, many=True).data)

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = ValidationInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        feedback = submit_validation(
            self.actor,
            rollout,
            campus=get_scoped_or_404(scoped_queries.campuses(self.actor),
                                     data.pop("campus_id", None)),
            **data,
        )
        return Response(ValidationFeedbackSerializer(feedback).data,
                        status=status.HTTP_201_CREATED)
