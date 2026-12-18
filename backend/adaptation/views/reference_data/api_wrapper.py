from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404, query_list
from adaptation.constants import enums
from adaptation.constants.enums import CSI_ROLES, ContactDesignation
from adaptation.constants.permissions import ROLE_PERMISSIONS, Permission
from adaptation.constants.workflows import ROLLOUT_TRANSITIONS
from adaptation.domain import access_policy as policy
from adaptation.exceptions import DomainError
from adaptation.interactors.calendars import copy_calendar_from_batch, upsert_term_calendar
from adaptation.interactors.common import holidays
from adaptation.interactors.semesters import create_semester
from adaptation.models import Program, UniversityContact
from adaptation.presenters.inputs import CopyCalendarInput, SemesterInput, TermCalendarInput
from adaptation.presenters.serializers import (
    ContactSerializer,
    ContentTeamSerializer,
    ProgramSerializer,
    TermSerializer,
    UniversitySerializer,
    UniversityTermCalendarSerializer,
    user_brief,
)
from adaptation.storages import scoped_queries

META_ENUMS = (
    "Role", "InitiatedBySide", "ContactDesignation", "RolloutStatus", "WaitingOn", "SlaStatus",
    "SlotFeasibilityStatus", "ContentStage", "CommunicationEntryType", "CommunicationChannel",
    "Visibility", "UniversityRequirementCategory", "DeviationCategory", "DeliveryFeedbackChannel",
)


def _choices(enum_cls) -> list[dict]:
    return [{"value": value, "label": label} for value, label in enum_cls.choices]


def _workflow(transitions) -> list[dict]:
    return [
        {
            "action": t.action,
            "label": t.label,
            "from_states": sorted(t.from_states),
            "to_state": t.to_state,
            "permission": t.permission,
            "requires_reason": t.requires_reason,
        }
        for t in transitions
    ]


class MetaView(ActorAPIView):
    def get(self, request):
        return Response({
            "enums": {name: _choices(getattr(enums, name)) for name in META_ENUMS},
            "csi_head_review_statuses": sorted(enums.CSI_HEAD_REVIEW_STATUSES),
            "permissions": _choices(Permission),
            "role_permissions": {role: sorted(perms) for role, perms in ROLE_PERMISSIONS.items()},
            "workflows": {"rollout": _workflow(ROLLOUT_TRANSITIONS)},
        })


class ProgramListView(ActorAPIView):
    def get(self, request):
        programs = Program.objects.filter(is_active=True)
        if self.actor.program_id:
            programs = programs.filter(pk=self.actor.program_id)
        return Response(ProgramSerializer(programs, many=True).data)


class TermListView(ActorAPIView):
    """Semesters. Any CSI user can add one; it is then shared across the program."""

    def get(self, request):
        terms = scoped_queries.terms(self.actor)
        search = request.query_params.get("search")
        if search:
            terms = terms.filter(Q(name__icontains=search) | Q(code__icontains=search))
        university_id = self.actor.university_id
        if request.query_params.get("for_adaptation") == "1" and university_id:
            context = {**self.context(), "university_id": str(university_id)}
        else:
            context = self.context()
        return Response(TermSerializer(terms, many=True, context=context).data)

    def post(self, request):
        payload = SemesterInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        program_id = data.get("program_id") or self.actor.program_id
        if program_id is None:
            programs = list(Program.objects.filter(is_active=True)[:2])
            if len(programs) != 1:
                raise DomainError("Select a program for this semester.")
            program = programs[0]
        else:
            program = get_scoped_or_404(Program.objects.all(), program_id)
        term = create_semester(self.actor, program=program, name=data["name"],
                               start_date=data["start_date"], end_date=data["end_date"])
        return Response(TermSerializer(term).data, status=status.HTTP_201_CREATED)


class UniversityListView(ActorAPIView):
    def get(self, request):
        return Response(UniversitySerializer(scoped_queries.universities(self.actor),
                                             many=True).data)


class UniversityDetailView(ActorAPIView):
    def get(self, request, pk):
        university = get_scoped_or_404(scoped_queries.universities(self.actor), pk)
        return Response(UniversitySerializer(university).data)


class ContactInput(serializers.Serializer):
    university_id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=255, required=False)
    designation = serializers.ChoiceField(choices=ContactDesignation.choices, required=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True)
    has_portal_login = serializers.BooleanField(required=False)


CONTACT_FIELDS = ("name", "designation", "email", "phone", "has_portal_login")


class ContactListView(ActorAPIView):
    def get(self, request):
        contacts = scoped_queries.contacts(self.actor)
        if request.query_params.get("university"):
            contacts = contacts.filter(university_id=request.query_params["university"])
        designations = query_list(request, "designation")
        if designations:
            contacts = contacts.filter(designation__in=designations)
        return Response(ContactSerializer(contacts, many=True).data)

    def post(self, request):
        policy.require(self.actor, Permission.MANAGE_CONTACTS)
        payload = ContactInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if not all(data.get(key) for key in ("university_id", "name", "designation")):
            raise DomainError("University, name and designation are required.")
        university = get_scoped_or_404(scoped_queries.universities(self.actor),
                                       data["university_id"])
        contact = UniversityContact.objects.create(
            university=university, **{key: data[key] for key in CONTACT_FIELDS if key in data}
        )
        return Response(ContactSerializer(contact).data, status=status.HTTP_201_CREATED)


class ContactDetailView(ActorAPIView):
    def get(self, request, pk):
        return Response(ContactSerializer(
            get_scoped_or_404(scoped_queries.contacts(self.actor), pk)
        ).data)

    def patch(self, request, pk):
        policy.require(self.actor, Permission.MANAGE_CONTACTS)
        contact = get_scoped_or_404(scoped_queries.contacts(self.actor), pk)
        payload = ContactInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        for key in CONTACT_FIELDS:
            if key in payload.validated_data:
                setattr(contact, key, payload.validated_data[key])
        contact.save()
        return Response(ContactSerializer(contact).data)


class ContentTeamListView(ActorAPIView):
    """Active content teams, for choosing who a rollout is handed over to."""

    def get(self, request):
        policy.require(self.actor, Permission.VIEW_INTERNAL)
        return Response(ContentTeamSerializer(scoped_queries.content_teams(self.actor),
                                              many=True).data)


class TermCalendarListView(ActorAPIView):
    """Per-university semester calendars used for automated LTP slot feasibility."""

    def get(self, request):
        policy.require(self.actor, Permission.VIEW_INTERNAL)
        calendars = scoped_queries.term_calendars(self.actor)
        if term_ids := query_list(request, "term"):
            calendars = calendars.filter(term_id__in=term_ids)
        if batch_ids := query_list(request, "batch"):
            calendars = calendars.filter(batch_id__in=batch_ids)
        if sem := request.query_params.get("semester_number"):
            if sem.isdigit():
                calendars = calendars.filter(semester_number=int(sem))
        if university_ids := query_list(request, "university"):
            calendars = calendars.filter(university_id__in=university_ids)
        context = {**self.context(), "holidays": holidays()}
        return Response(UniversityTermCalendarSerializer(calendars, many=True,
                                                         context=context).data)

    def put(self, request):
        policy.require(self.actor, Permission.MANAGE_CALENDARS)
        payload = TermCalendarInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        university = get_scoped_or_404(scoped_queries.universities(self.actor),
                                       data.pop("university_id"))
        term_id = data.pop("term_id", None)
        batch_id = data.pop("batch_id", None)
        semester_number = data.pop("semester_number", None)
        term = get_scoped_or_404(scoped_queries.terms(self.actor), term_id) if term_id else None
        batch = get_scoped_or_404(scoped_queries.batches(self.actor), batch_id) if batch_id else None
        calendar = upsert_term_calendar(
            self.actor, university=university, term=term, batch=batch,
            semester_number=semester_number, data=data,
        )
        context = {**self.context(), "holidays": holidays()}
        return Response(UniversityTermCalendarSerializer(calendar, context=context).data)


class TermCalendarCopyView(ActorAPIView):
    """Copy a university's calendar from another batch-semester (#36)."""

    def post(self, request):
        policy.require(self.actor, Permission.MANAGE_CALENDARS)
        payload = CopyCalendarInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        university = get_scoped_or_404(scoped_queries.universities(self.actor),
                                       data["university_id"])
        source_batch = get_scoped_or_404(scoped_queries.batches(self.actor),
                                         data["source_batch_id"])
        target_batch = get_scoped_or_404(scoped_queries.batches(self.actor),
                                         data["target_batch_id"])
        calendar = copy_calendar_from_batch(
            self.actor,
            university=university,
            source_batch=source_batch,
            source_semester_number=data["source_semester_number"],
            target_batch=target_batch,
            target_semester_number=data["target_semester_number"],
        )
        context = {**self.context(), "holidays": holidays()}
        return Response(UniversityTermCalendarSerializer(calendar, context=context).data)


class UserListView(ActorAPIView):
    """CSI coordinators and heads for owner and coordinator pickers."""

    def get(self, request):
        policy.require(self.actor, Permission.VIEW_INTERNAL)
        users = get_user_model().objects.filter(
            is_active=True, profile__role__in=CSI_ROLES
        ).select_related("profile").order_by("first_name", "username")
        return Response([user_brief(user) for user in users])
