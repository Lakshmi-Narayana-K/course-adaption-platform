from django.db.models import Q
from django.http import Http404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404
from adaptation.constants.enums import ReviewStatus
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.exceptions import DomainError
from adaptation.interactors import courses as course_interactors
from adaptation.models import CourseEditProposal, Program
from adaptation.presenters.inputs import (
    BaseVersionInput,
    CourseInput,
    CourseUpdateInput,
    ReviewInput,
)
from adaptation.presenters.serializers import (
    CourseEditProposalSerializer,
    CourseSerializer,
    CourseVersionSerializer,
)
from adaptation.storages import scoped_queries
from adaptation.storages.artifact_storage import ArtifactStorageService


def _resolve_program(actor, program_id):
    program_id = program_id or actor.program_id
    if program_id is None:
        programs = list(Program.objects.filter(is_active=True)[:2])
        if len(programs) != 1:
            raise DomainError("Select a program for this course.")
        return programs[0]
    return get_scoped_or_404(Program.objects.all(), program_id)


class CourseListView(ActorAPIView):
    def get(self, request):
        catalog = request.query_params.get("catalog") in ("1", "true", "yes")
        courses = scoped_queries.courses(self.actor, catalog=catalog)
        search = request.query_params.get("search")
        if search:
            courses = courses.filter(Q(code__icontains=search) | Q(title__icontains=search))
        if request.query_params.get("pending_review") and not self.actor.is_university_scoped:
            awaiting = ReviewStatus.AWAITING_CSI_HEAD
            courses = courses.filter(
                Q(versions__rollout__isnull=True, versions__review_status=awaiting)
                | Q(edit_proposals__status=awaiting)
            ).distinct()
        return Response(CourseSerializer(courses, many=True, context=self.context()).data)

    def post(self, request):
        payload = CourseInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        program = _resolve_program(self.actor, data.pop("program_id", None))
        course = course_interactors.create_course(self.actor, program=program, data=data)
        return Response(CourseSerializer(course, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class CourseDetailView(ActorAPIView):
    def get(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        return Response(CourseSerializer(course, context=self.context()).data)

    def patch(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        payload = CourseUpdateInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("program_id", None)
        ask_csi_head = data.pop("ask_csi_head", False)
        course = course_interactors.update_course(self.actor, course, data,
                                                  ask_csi_head=ask_csi_head)
        return Response(CourseSerializer(course, context=self.context()).data)


class CourseVersionListView(ActorAPIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        versions = scoped_queries.course_versions(self.actor).filter(course=course).order_by(
            "rollout__university__code", "-version_number"
        )
        if request.query_params.get("scope") == "base":
            versions = versions.filter(rollout__isnull=True)
        return Response(CourseVersionSerializer(versions, many=True, context=self.context()).data)

    def post(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        payload = BaseVersionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        version = course_interactors.upload_base_version(
            self.actor, course, **payload.validated_data
        )
        return Response(CourseVersionSerializer(version, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class VersionDetailView(ActorAPIView):
    def get(self, request, pk):
        version = get_scoped_or_404(scoped_queries.course_versions(self.actor), pk)
        return Response(CourseVersionSerializer(version, context=self.context()).data)


class VersionReviewView(ActorAPIView):
    """The CSI Head approving a coordinator's base version or sending it back."""

    def post(self, request, pk):
        version = get_scoped_or_404(scoped_queries.course_versions(self.actor), pk)
        payload = ReviewInput(data=request.data)
        payload.is_valid(raise_exception=True)
        version = course_interactors.review_base_version(
            self.actor, version, action=payload.validated_data["action"],
            note=payload.validated_data["reason"],
        )
        return Response(CourseVersionSerializer(version, context=self.context()).data)


class CourseEditReviewView(ActorAPIView):
    def post(self, request, pk):
        policy.require(self.actor, Permission.VIEW_INTERNAL)
        proposal = get_scoped_or_404(
            CourseEditProposal.objects.filter(course__in=scoped_queries.courses(self.actor)), pk
        )
        payload = ReviewInput(data=request.data)
        payload.is_valid(raise_exception=True)
        proposal = course_interactors.review_course_edit(
            self.actor, proposal, action=payload.validated_data["action"],
            note=payload.validated_data["reason"],
        )
        return Response(CourseEditProposalSerializer(proposal).data)


class VersionDocumentView(ActorAPIView):
    def get(self, request, pk):
        version = get_scoped_or_404(scoped_queries.course_versions(self.actor), pk)
        if not version.artifact_file:
            raise Http404
        return ArtifactStorageService.stream(
            version.artifact_file,
            version.artifact_original_name or f"{version.course.code}-{version.label}.docx",
        )
