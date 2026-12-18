from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from adaptation.constants.enums import ContactDesignation, Role
from adaptation.domain.access_policy import build_actor
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.management.demo_documents import build_course_document
from adaptation.models import (
    ContentTeam,
    Notification,
    Program,
    Term,
    University,
    UniversityContact,
    UserProfile,
)
from adaptation.storages.artifact_storage import DOCX_CONTENT_TYPE


class World:
    """A small, fully wired organisation: three universities with portals, and a PY101 base
    version the CSI Head approved."""

    def __init__(self) -> None:
        self.program = Program.objects.create(code="NIAT", name="NIAT")
        self.term = Term.objects.create(program=self.program, code="T1", name="Term 1",
                                        start_date=date(2026, 7, 1), end_date=date(2026, 12, 1))
        self.uni_a = self._university("UA", portal=True)
        self.uni_b = self._university("UB", portal=True)
        self.uni_c = self._university("UC", portal=True)

        self.csi = self._user("csi", Role.CSI_MEMBER)
        self.head = self._user("head", Role.CSI_ADMIN)
        self.platform = self._user("platform", Role.PLATFORM_ADMIN)
        self.content = self._user("content", Role.CONTENT_TEAM)
        self.content_other = self._user("content_other", Role.CONTENT_TEAM)
        self.program_ops = self._user("program_ops", Role.PROGRAM_OPS)
        self.team = ContentTeam.objects.create(program=self.program, name="Python team")
        self.team.members.add(self.content)
        self.other_team = ContentTeam.objects.create(program=self.program, name="Web team")
        self.other_team.members.add(self.content_other)
        self.univ_a = self._user("univ_a", Role.UNIVERSITY_ADMIN, university=self.uni_a)
        self.member_a = self._user("member_a", Role.UNIVERSITY_MEMBER, university=self.uni_a)
        self.univ_b = self._user("univ_b", Role.UNIVERSITY_ADMIN, university=self.uni_b)
        self.univ_c = self._user("univ_c", Role.UNIVERSITY_ADMIN, university=self.uni_c)
        for university in (self.uni_a, self.uni_b, self.uni_c):
            university.default_coordinator = self.csi
            university.save(update_fields=["default_coordinator"])
        self.no_profile = get_user_model().objects.create_user(username="nobody", password="x")

        self.contact_a = UniversityContact.objects.create(
            university=self.uni_a, name="Dean A", designation=ContactDesignation.DEAN
        )
        self.contact_b = UniversityContact.objects.create(
            university=self.uni_b, name="Dean B", designation=ContactDesignation.DEAN
        )
        self.course = course_ops.create_course(self.actor(self.csi), program=self.program,
                                               data={"code": "PY101", "title": "Python"})
        self.base = self.approved_base(gdoc("base-v1"))
        Notification.objects.all().delete()

    def _university(self, code, *, portal):
        return University.objects.create(program=self.program, code=code, name=f"Uni {code}",
                                         portal_login_enabled=portal)

    def _user(self, username, role, *, university=None):
        user = get_user_model().objects.create_user(
            username=username, password="pass1234", email=f"{username}@example.com",
            first_name=username.title(),
        )
        UserProfile.objects.create(user=user, role=role, university=university,
                                   program=None if university else self.program)
        return user

    def actor(self, user):
        return build_actor(user)

    def client(self, user) -> APIClient:
        client = APIClient()
        client.force_authenticate(user)
        return client

    def approved_base(self, url=None, artifact_file=None):
        """A coordinator's base upload, sent to the CSI Head, who approved it."""
        version = course_ops.upload_base_version(
            self.actor(self.csi), self.course, artifact_file=artifact_file,
            artifact_url="" if artifact_file else url or gdoc("base"), ask_csi_head=True,
        )
        return course_ops.review_base_version(self.actor(self.head), version, action="approve")

    def raise_rollout(self, university=None, *, ask_csi_head=True):
        """Coordinator raises the course, by default asking the CSI Head to approve first."""
        return rollout_ops.raise_for_approval(
            self.actor(self.csi), course=self.course, term=self.term,
            universities=[university or self.uni_a], ask_csi_head=ask_csi_head,
        )[0]

    def send(self, university=None):
        """Raised and approved by the CSI Head: waiting on the university."""
        return self.act(self.raise_rollout(university), self.head, "approve_and_send")

    def act(self, rollout, user, action, reason="", **extra):
        rollout.refresh_from_db()
        return rollout_ops.transition_rollout(self.actor(user), rollout, action=action,
                                              note=reason, **extra)

    def version(self, rollout, url=None, artifact_file=None):
        return course_ops.upload_rollout_version(
            self.actor(self.csi), rollout, artifact_file=artifact_file,
            artifact_url="" if artifact_file else url or gdoc("adapted"),
        )


def gdoc(name: str) -> str:
    return f"https://docs.google.com/document/d/{name}/edit"


def gsheets(name: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{name}/edit"


def docx_upload(name: str = "outline.docx", text: str = "Course outline"):
    content = build_course_document(course_code="PY101", course_title="Python",
                                    version_name=text, audience="Test", changes=[])
    return SimpleUploadedFile(name, content, content_type=DOCX_CONTENT_TYPE)


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def isolated_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def world(db) -> World:
    return World()
