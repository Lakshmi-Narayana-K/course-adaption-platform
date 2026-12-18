from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404
from adaptation.domain import access_policy as policy
from adaptation.exceptions import DomainError
from adaptation.constants.enums import Role
from adaptation.interactors import batches as batch_ops
from adaptation.interactors import platform_admin as platform_ops
from adaptation.models import University
from adaptation.presenters.inputs import (
    ArchiveCourseByCodeInput,
    MapRolloutBatchInput,
    PortalUserRoleInput,
    UniversityCoordinatorInput,
)
from adaptation.presenters.serializers import RolloutListSerializer, UniversitySerializer, user_brief
from adaptation.storages import scoped_queries

User = get_user_model()


class PlatformUserListView(ActorAPIView):
    def get(self, request):
        users = platform_ops.list_portal_users(self.actor)
        return Response([
            {
                **user_brief(user),
                "role": user.profile.role,
                "role_display": Role(user.profile.role).label,
                "university_code": user.profile.university.code if user.profile.university_id else None,
            }
            for user in users
        ])


class PlatformUserDetailView(ActorAPIView):
    def patch(self, request, pk):
        payload = PortalUserRoleInput(data=request.data)
        payload.is_valid(raise_exception=True)
        user = get_scoped_or_404(
            User.objects.filter(is_active=True, profile__isnull=False).select_related("profile"),
            pk,
        )
        platform_ops.update_portal_user_role(self.actor, user, role=payload.validated_data["role"])
        return Response(user_brief(user))


class PlatformArchiveCourseView(ActorAPIView):
    def post(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor, include_archived=True), pk)
        if course.archived_at is not None:
            raise DomainError("This course is already archived.")
        platform_ops.archive_course(self.actor, course)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlatformArchiveRolloutView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor, include_archived=True), pk)
        if rollout.archived_at is not None:
            raise DomainError("This rollout is already archived.")
        platform_ops.archive_rollout(self.actor, rollout)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlatformArchiveCourseByCodeView(ActorAPIView):
    def post(self, request):
        payload = ArchiveCourseByCodeInput(data=request.data)
        payload.is_valid(raise_exception=True)
        from adaptation.models import Program

        program_id = self.actor.program_id
        if program_id is None:
            program_id = Program.objects.filter(is_active=True).values_list("id", flat=True).first()
        if program_id is None:
            raise DomainError("No program is configured.")
        platform_ops.archive_course_by_code(
            self.actor, program_id=program_id, code=payload.validated_data["code"],
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlatformUniversityCoordinatorView(ActorAPIView):
    def patch(self, request, pk):
        payload = UniversityCoordinatorInput(data=request.data)
        payload.is_valid(raise_exception=True)
        university = get_scoped_or_404(
            University.objects.select_related("default_coordinator"), pk,
        )
        platform_ops.set_university_default_coordinator(
            self.actor, university,
            coordinator_id=payload.validated_data["default_coordinator_id"],
        )
        return Response(UniversitySerializer(university).data)


class PlatformUnmappedRolloutsView(ActorAPIView):
    """Legacy term-only rollouts not yet mapped to a batch & semester (#37)."""

    def get(self, request):
        from adaptation.constants.permissions import Permission

        policy.require(self.actor, Permission.MANAGE_BATCHES)
        rollouts = scoped_queries.rollouts(self.actor).filter(batch__isnull=True)
        return Response(RolloutListSerializer(rollouts, many=True, context=self.context()).data)


class PlatformMapRolloutBatchView(ActorAPIView):
    """Map a legacy rollout to its batch and semester (#37)."""

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = MapRolloutBatchInput(data=request.data)
        payload.is_valid(raise_exception=True)
        batch = get_scoped_or_404(
            scoped_queries.batches(self.actor), payload.validated_data["batch_id"]
        )
        rollout = batch_ops.map_rollout_to_batch(
            self.actor,
            rollout,
            batch=batch,
            semester_number=payload.validated_data["semester_number"],
        )
        return Response(RolloutListSerializer(rollout, context=self.context()).data)