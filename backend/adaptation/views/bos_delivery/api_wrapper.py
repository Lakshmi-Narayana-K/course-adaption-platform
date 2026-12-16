from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404
from adaptation.interactors import bos_delivery
from adaptation.presenters.inputs import (
    DeliveryFeedbackInput,
    DeliveryFeedbackUpdateInput,
    RolloutDeviationInput,
    RolloutDeviationUpdateInput,
    UniversityRequirementInput,
)
from adaptation.models import DeliveryFeedback, RolloutDeviation
from adaptation.presenters.serializers import (
    DeliveryFeedbackSerializer,
    RolloutDeviationSerializer,
    UniversityRequirementSerializer,
)
from adaptation.storages import scoped_queries


class UniversityRequirementListView(ActorAPIView):
    def get(self, request, university_id):
        university = get_scoped_or_404(scoped_queries.universities(self.actor), university_id)
        items = bos_delivery.list_requirements(self.actor, university)
        return Response(UniversityRequirementSerializer(items, many=True).data)

    def post(self, request, university_id):
        university = get_scoped_or_404(scoped_queries.universities(self.actor), university_id)
        payload = UniversityRequirementInput(data=request.data)
        payload.is_valid(raise_exception=True)
        item = bos_delivery.create_requirement(self.actor, university, **payload.validated_data)
        return Response(
            UniversityRequirementSerializer(item).data,
            status=status.HTTP_201_CREATED,
        )


class RolloutDeviationListView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = RolloutDeviationInput(data=request.data)
        payload.is_valid(raise_exception=True)
        deviation = bos_delivery.add_deviation(self.actor, rollout, **payload.validated_data)
        return Response(
            RolloutDeviationSerializer(deviation).data,
            status=status.HTTP_201_CREATED,
        )


class RolloutDeviationDetailView(ActorAPIView):
    def patch(self, request, pk, deviation_id):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        deviation = get_scoped_or_404(RolloutDeviation.objects.filter(rollout=rollout), deviation_id)
        payload = RolloutDeviationUpdateInput(data=request.data)
        payload.is_valid(raise_exception=True)
        deviation = bos_delivery.update_deviation(self.actor, deviation, **payload.validated_data)
        return Response(RolloutDeviationSerializer(deviation).data)

    def delete(self, request, pk, deviation_id):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        deviation = get_scoped_or_404(RolloutDeviation.objects.filter(rollout=rollout), deviation_id)
        bos_delivery.delete_deviation(self.actor, deviation)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeliveryTrackerView(ActorAPIView):
    """Live rollouts visible to Instructor Ops (and internal CSI)."""

    def get(self, request):
        rollouts = scoped_queries.rollouts(self.actor).filter(
            status__in=("live", "with_program_ops"),
        )
        from adaptation.presenters.serializers import RolloutListSerializer
        return Response(RolloutListSerializer(rollouts, many=True, context=self.context()).data)


class DeliveryFeedbackListView(ActorAPIView):
    def get(self, request):
        rollout_ids = scoped_queries.rollouts(self.actor).values_list("id", flat=True)
        feedback = (
            DeliveryFeedback.objects.filter(rollout_id__in=rollout_ids)
            .select_related(
                "rollout__university", "rollout__course", "rollout__term",
                "reported_by", "owner",
            )
        )
        return Response(DeliveryFeedbackSerializer(feedback, many=True).data)

    def post(self, request):
        payload = DeliveryFeedbackInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), data.pop("rollout_id"))
        item = bos_delivery.log_delivery_feedback(self.actor, rollout, **data)
        return Response(
            DeliveryFeedbackSerializer(item).data,
            status=status.HTTP_201_CREATED,
        )


class DeliveryFeedbackDetailView(ActorAPIView):
    def patch(self, request, pk):
        rollout_ids = scoped_queries.rollouts(self.actor).values_list("id", flat=True)
        item = get_scoped_or_404(
            DeliveryFeedback.objects.filter(rollout_id__in=rollout_ids).select_related("owner"),
            pk,
        )
        payload = DeliveryFeedbackUpdateInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        owner_id = data.pop("owner_id", None)
        clear_owner = "owner_id" in request.data and owner_id is None
        item = bos_delivery.update_delivery_feedback(
            self.actor, item, status=data.get("status"), owner_id=owner_id, clear_owner=clear_owner,
        )
        return Response(DeliveryFeedbackSerializer(item).data)