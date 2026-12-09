from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from adaptation.constants.enums import ContactDesignation, RequestType, Role, TeamCode
from adaptation.domain.access_policy import build_actor
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import (
    Campus,
    Program,
    Team,
    Term,
    University,
    UniversityContact,
    UserProfile,
)


class World:
    """A small, fully wired organisation: two portal universities and one without portal."""

    def __init__(self) -> None:
        self.program = Program.objects.create(code="NIAT", name="NIAT")
        self.teams = {code: Team.objects.create(code=code, name=code.label) for code in TeamCode}
        self.term = Term.objects.create(program=self.program, code="T1", name="Term 1",
                                        start_date=date(2026, 7, 1), end_date=date(2026, 12, 1))
        self.uni_a = self._university("UA", portal=True)
        self.uni_b = self._university("UB", portal=True, bos=True)
        self.uni_c = self._university("UC", portal=False)
        self.campus_a = Campus.objects.create(university=self.uni_a, name="A Main", code="MAIN")
        self.campus_b = Campus.objects.create(university=self.uni_b, name="B Main", code="MAIN")

        self.csi = self._user("csi", Role.CSI_COORDINATOR, team=TeamCode.CSI_INFRA)
        self.content = self._user("content", Role.CONTENT, team=TeamCode.CONTENT)
        self.member = self._user("member", Role.TEAM_MEMBER, team=TeamCode.ACADEMIC_OPS)
        self.leader = self._user("leader", Role.LEADERSHIP)
        self.univ_a = self._user("univ_a", Role.UNIVERSITY_USER, university=self.uni_a)
        self.univ_b = self._user("univ_b", Role.UNIVERSITY_USER, university=self.uni_b)
        self.univ_c = self._user("univ_c", Role.UNIVERSITY_USER, university=self.uni_c)
        self.instructor_a = self._user("instructor_a", Role.INSTRUCTOR_VALIDATOR,
                                       university=self.uni_a, campus=self.campus_a)
        self.no_profile = get_user_model().objects.create_user(username="nobody", password="x")

        self.contact_a = UniversityContact.objects.create(
            university=self.uni_a, name="Dean A", designation=ContactDesignation.DEAN
        )
        self.contact_b = UniversityContact.objects.create(
            university=self.uni_b, name="Dean B", designation=ContactDesignation.DEAN
        )
        self.course = course_ops.create_course(self.actor(self.content), program=self.program,
                                               data={"code": "PY101", "title": "Python",
                                                     "base_content_hours": Decimal("60")})
        self.base = course_ops.create_base_version(
            self.actor(self.content), self.course, version_label="v1.0", publish=True,
            artifact_url="https://example.com/v1", content_hours=Decimal("60"),
        )

    def _university(self, code, *, portal, bos=False):
        return University.objects.create(program=self.program, code=code, name=f"Uni {code}",
                                         portal_login_enabled=portal, requires_bos_approval=bos)

    def _user(self, username, role, *, team=None, university=None, campus=None):
        user = get_user_model().objects.create_user(
            username=username, password="pass1234", email=f"{username}@example.com",
            first_name=username.title(),
        )
        UserProfile.objects.create(
            user=user, role=role, team=self.teams[team] if team else None,
            program=None if university else self.program, university=university, campus=campus,
        )
        return user

    def actor(self, user):
        return build_actor(user)

    def client(self, user) -> APIClient:
        client = APIClient()
        client.force_authenticate(user)
        return client

    def share(self, university=None, course=None):
        return rollout_ops.share_base_version(
            self.actor(self.csi), base_version=self.base, term=self.term,
            universities=[university or self.uni_a],
        )[0]

    def change_request(self, rollout, *, user=None, request_type=RequestType.SYLLABUS_EDIT,
                       **extra):
        return cr_ops.create_change_request(
            self.actor(user or self.csi), rollout=rollout, request_type=request_type,
            description="Please change something.", **extra,
        )


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def world(db) -> World:
    return World()
