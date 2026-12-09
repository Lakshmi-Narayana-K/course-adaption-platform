from django.contrib.auth import get_user_model
from rest_framework import serializers, status
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView, get_scoped_or_404, query_list
from adaptation.constants import enums
from adaptation.constants.enums import INTERNAL_ROLES, ContactDesignation
from adaptation.constants.workflows import CHANGE_REQUEST_TRANSITIONS, ROLLOUT_TRANSITIONS
from adaptation.domain import access_policy as policy
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.models import Program, Team, UniversityContact
from adaptation.presenters.serializers import (
    CampusSerializer,
    ContactSerializer,
    ProgramSerializer,
    TeamSerializer,
    TermSerializer,
    UniversitySerializer,
    user_brief,
)
from adaptation.storages import scoped_queries

META_ENUMS = (
    "Role", "TeamCode", "ContactDesignation", "PublishStatus", "RolloutStatus", "ApprovalType",
    "ApprovalDecision", "RequestType", "RequestSource", "ChangeRequestStatus", "Priority",
    "SlaStatus", "CommunicationEntryType", "CommunicationChannel", "Visibility",
    "ValidationOutcome",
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
            "allowed_roles": sorted(t.allowed_roles),
            "requires_reason": t.requires_reason,
            "guard": t.guard,
        }
        for t in transitions
    ]


class MetaView(ActorAPIView):
    def get(self, request):
        return Response({
            "enums": {name: _choices(getattr(enums, name)) for name in META_ENUMS},
            "terminal_request_statuses": sorted(enums.TERMINAL_REQUEST_STATUSES),
            "workflows": {
                "rollout": _workflow(ROLLOUT_TRANSITIONS),
                "change_request": _workflow(CHANGE_REQUEST_TRANSITIONS),
            },
        })


class ProgramListView(ActorAPIView):
    def get(self, request):
        programs = Program.objects.filter(is_active=True)
        if self.actor.program_id:
            programs = programs.filter(pk=self.actor.program_id)
        return Response(ProgramSerializer(programs, many=True).data)


class TeamListView(ActorAPIView):
    def get(self, request):
        return Response(TeamSerializer(Team.objects.filter(is_active=True), many=True).data)


class TermListView(ActorAPIView):
    def get(self, request):
        return Response(TermSerializer(scoped_queries.terms(self.actor), many=True).data)


class UniversityListView(ActorAPIView):
    def get(self, request):
        universities = scoped_queries.universities(self.actor).prefetch_related("campuses")
        return Response(UniversitySerializer(universities, many=True).data)


class UniversityDetailView(ActorAPIView):
    def get(self, request, pk):
        university = get_scoped_or_404(scoped_queries.universities(self.actor), pk)
        return Response(UniversitySerializer(university).data)


class CampusListView(ActorAPIView):
    def get(self, request):
        campuses = scoped_queries.campuses(self.actor)
        if request.query_params.get("university"):
            campuses = campuses.filter(university_id=request.query_params["university"])
        return Response(CampusSerializer(campuses, many=True).data)


class ContactInput(serializers.Serializer):
    university_id = serializers.UUIDField(required=False)
    campus_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=255, required=False)
    designation = serializers.ChoiceField(choices=ContactDesignation.choices, required=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True)


CONTACT_FIELDS = ("name", "designation", "email", "phone")


def _resolve_campus(actor, university_id, campus_id):
    if campus_id is None:
        return None
    campus = get_scoped_or_404(scoped_queries.campuses(actor), campus_id)
    if campus.university_id != university_id:
        raise DomainError("The campus belongs to a different university.")
    return campus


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
        policy.ensure_can_coordinate(self.actor)
        payload = ContactInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if not all(data.get(key) for key in ("university_id", "name", "designation")):
            raise DomainError("University, name and designation are required.")
        university = get_scoped_or_404(scoped_queries.universities(self.actor),
                                       data["university_id"])
        contact = UniversityContact.objects.create(
            university=university,
            campus=_resolve_campus(self.actor, university.pk, data.get("campus_id")),
            **{key: data[key] for key in CONTACT_FIELDS if key in data},
        )
        return Response(ContactSerializer(contact).data, status=status.HTTP_201_CREATED)


class ContactDetailView(ActorAPIView):
    def get(self, request, pk):
        return Response(ContactSerializer(
            get_scoped_or_404(scoped_queries.contacts(self.actor), pk)
        ).data)

    def patch(self, request, pk):
        policy.ensure_can_coordinate(self.actor)
        contact = get_scoped_or_404(scoped_queries.contacts(self.actor), pk)
        payload = ContactInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        for key in CONTACT_FIELDS:
            if key in data:
                setattr(contact, key, data[key])
        if "campus_id" in data:
            contact.campus = _resolve_campus(self.actor, contact.university_id, data["campus_id"])
        contact.save()
        return Response(ContactSerializer(contact).data)


class UserListView(ActorAPIView):
    """Internal users for owner/assignee pickers."""

    def get(self, request):
        if not self.actor.is_internal:
            raise PermissionDeniedError("Only internal teams can browse users.")
        users = get_user_model().objects.filter(
            is_active=True, profile__role__in=INTERNAL_ROLES
        ).select_related("profile").order_by("first_name", "username")
        roles = query_list(request, "role")
        if roles:
            users = users.filter(profile__role__in=roles)
        if request.query_params.get("team"):
            users = users.filter(profile__team__code=request.query_params["team"])
        return Response([user_brief(user) for user in users])
