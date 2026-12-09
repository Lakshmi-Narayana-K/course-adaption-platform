from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404, query_list
from adaptation.interactors import slots as slot_interactors
from adaptation.presenters.inputs import SlotInput, SlotUpdateInput
from adaptation.presenters.serializers import SlotInfoSerializer
from adaptation.storages import scoped_queries


class SlotListView(ActorAPIView):
    def get(self, request):
        slots = scoped_queries.slot_infos(self.actor)
        for param, lookup in (("university", "university_id__in"), ("course", "course_id__in"),
                              ("term", "term_id__in")):
            values = query_list(request, param)
            if values:
                slots = slots.filter(**{lookup: values})
        rows = SlotInfoSerializer(slots, many=True).data
        fit = request.query_params.get("fit_status")
        if fit:
            rows = [row for row in rows if row["fit_status"] == fit]
        return Response(rows)

    def post(self, request):
        payload = SlotInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        slot = slot_interactors.upsert_slot(
            self.actor,
            university=get_scoped_or_404(scoped_queries.universities(self.actor),
                                         data.pop("university_id")),
            course=get_scoped_or_404(scoped_queries.courses(self.actor), data.pop("course_id")),
            term=get_scoped_or_404(scoped_queries.terms(self.actor), data.pop("term_id")),
            data=data,
        )
        return Response(SlotInfoSerializer(slot).data, status=status.HTTP_201_CREATED)


class SlotDetailView(ActorAPIView):
    def get(self, request, pk):
        return Response(SlotInfoSerializer(
            get_scoped_or_404(scoped_queries.slot_infos(self.actor), pk)
        ).data)

    def patch(self, request, pk):
        slot = get_scoped_or_404(scoped_queries.slot_infos(self.actor), pk)
        payload = SlotUpdateInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        slot = slot_interactors.update_slot(self.actor, slot, dict(payload.validated_data))
        return Response(SlotInfoSerializer(slot).data)
