from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404
from adaptation.exceptions import DomainError
from adaptation.interactors import batches as batch_ops
from adaptation.models import Program
from adaptation.presenters.inputs import (
    BatchCurriculumInput,
    BatchInput,
    BatchUpdateInput,
)
from adaptation.presenters.serializers import BatchSerializer
from adaptation.storages import scoped_queries


class BatchListView(ActorAPIView):
    def get(self, request):
        return Response(BatchSerializer(scoped_queries.batches(self.actor), many=True).data)

    def post(self, request):
        payload = BatchInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        program_id = data.pop("program_id", None) or self.actor.program_id
        if program_id is None:
            programs = list(Program.objects.filter(is_active=True)[:2])
            if len(programs) != 1:
                raise DomainError("Select a program for this batch.")
            program = programs[0]
        else:
            program = get_scoped_or_404(Program.objects.all(), program_id)
        batch = batch_ops.create_batch(self.actor, program=program, data=data)
        return Response(BatchSerializer(batch).data, status=status.HTTP_201_CREATED)


class BatchDetailView(ActorAPIView):
    def get(self, request, pk):
        batch = get_scoped_or_404(scoped_queries.batches(self.actor), pk)
        return Response(BatchSerializer(batch).data)

    def patch(self, request, pk):
        batch = get_scoped_or_404(scoped_queries.batches(self.actor), pk)
        payload = BatchUpdateInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        batch = batch_ops.update_batch(self.actor, batch, dict(payload.validated_data))
        return Response(BatchSerializer(batch).data)


class BatchCurriculumView(ActorAPIView):
    def put(self, request, pk):
        batch = get_scoped_or_404(scoped_queries.batches(self.actor), pk)
        payload = BatchCurriculumInput(data=request.data)
        payload.is_valid(raise_exception=True)
        batch_ops.set_batch_curriculum(
            self.actor,
            batch,
            semester_number=payload.validated_data["semester_number"],
            course_ids=payload.validated_data["course_ids"],
        )
        batch.refresh_from_db()
        return Response(BatchSerializer(batch).data)


class BatchCloseSemesterView(ActorAPIView):
    def post(self, request, pk):
        batch = get_scoped_or_404(scoped_queries.batches(self.actor), pk)
        result = batch_ops.close_batch_semester(self.actor, batch)
        batch.refresh_from_db()
        return Response({**result, "batch": BatchSerializer(batch).data})
