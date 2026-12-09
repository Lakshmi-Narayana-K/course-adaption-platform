from django.db.models import Q
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404
from adaptation.exceptions import DomainError
from adaptation.interactors import courses as course_interactors
from adaptation.interactors.slots import course_slot_fit
from adaptation.models import Program
from adaptation.presenters.inputs import BaseVersionInput, CourseInput
from adaptation.presenters.serializers import CourseSerializer, CourseVersionSerializer
from adaptation.storages import scoped_queries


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
        courses = scoped_queries.courses(self.actor)
        search = request.query_params.get("search")
        if search:
            courses = courses.filter(Q(code__icontains=search) | Q(title__icontains=search))
        return Response(CourseSerializer(courses, many=True).data)

    def post(self, request):
        payload = CourseInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        program = _resolve_program(self.actor, data.pop("program_id", None))
        course = course_interactors.create_course(self.actor, program=program, data=data)
        return Response(CourseSerializer(course).data, status=status.HTTP_201_CREATED)


class CourseDetailView(ActorAPIView):
    def get(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        return Response(CourseSerializer(course).data)

    def patch(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        payload = CourseInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("program_id", None)
        course = course_interactors.update_course(self.actor, course, data)
        return Response(CourseSerializer(course).data)


class CourseVersionListView(ActorAPIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        versions = scoped_queries.course_versions(self.actor).filter(course=course)
        scope = request.query_params.get("scope")
        if scope == "base":
            versions = versions.filter(university__isnull=True)
        elif scope == "adapted":
            versions = versions.filter(university__isnull=False)
        return Response(CourseVersionSerializer(versions, many=True, context=self.context()).data)

    def post(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        payload = BaseVersionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        parent = get_scoped_or_404(scoped_queries.course_versions(self.actor),
                                   data.pop("parent_version_id", None))
        version = course_interactors.create_base_version(
            self.actor, course, parent_version=parent, **data
        )
        return Response(CourseVersionSerializer(version, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class CourseSlotFitView(ActorAPIView):
    def get(self, request, pk):
        course = get_scoped_or_404(scoped_queries.courses(self.actor), pk)
        terms = scoped_queries.terms(self.actor).filter(program_id=course.program_id)
        term_id = request.query_params.get("term")
        term = get_scoped_or_404(terms, term_id) if term_id else terms.first()
        if term is None:
            return Response({"term": None, "rows": []})
        universities = scoped_queries.universities(self.actor).filter(
            program_id=course.program_id, is_active=True
        )
        return Response({
            "term": {"id": term.pk, "code": term.code, "name": term.name},
            "base_content_hours": course.base_content_hours,
            "rows": course_slot_fit(course, term, universities),
        })


class VersionDetailView(ActorAPIView):
    def get(self, request, pk):
        version = get_scoped_or_404(scoped_queries.course_versions(self.actor), pk)
        return Response(CourseVersionSerializer(version, context=self.context()).data)


class VersionPublishView(ActorAPIView):
    def post(self, request, pk):
        version = get_scoped_or_404(scoped_queries.course_versions(self.actor), pk)
        version = course_interactors.publish_version(self.actor, version)
        return Response(CourseVersionSerializer(version, context=self.context()).data)
