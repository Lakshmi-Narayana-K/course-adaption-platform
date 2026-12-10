from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from adaptation.constants.enums import ContactDesignation, RequestType, Role
from adaptation.domain.access_policy import build_actor
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.management.demo_documents import build_course_document
from adaptation.models import Program, Term, University, UniversityContact, UserProfile
from adaptation.storages.artifact_storage import DOCX_CONTENT_TYPE


class World:
    """A small, fully wired organisation: two portal universities and one without portal."""

    def __init__(self) -> None:
        self.program = Program.objects.create(code="NIAT", name="NIAT")
        self.term = Term.objects.create(program=self.program, code="T1", name="Term 1",
                                        start_date=date(2026, 7, 1), end_date=date(2026, 12, 1))
        self.uni_a = self._university("UA", portal=True)
        self.uni_b = self._university("UB", portal=True)
        self.uni_c = self._university("UC", portal=False)

        self.csi = self._user("csi", Role.CSI_COORDINATOR)
        self.head = self._user("head", Role.CSI_HEAD)
        self.leader = self._user("leader", Role.LEADERSHIP)
        self.univ_a = self._user("univ_a", Role.UNIVERSITY_USER, university=self.uni_a)
        self.univ_b = self._user("univ_b", Role.UNIVERSITY_USER, university=self.uni_b)
        self.univ_c = self._user("univ_c", Role.UNIVERSITY_USER, university=self.uni_c)
        self.no_profile = get_user_model().objects.create_user(username="nobody", password="x")

        self.contact_a = UniversityContact.objects.create(
            university=self.uni_a, name="Dean A", designation=ContactDesignation.DEAN
        )
        self.contact_b = UniversityContact.objects.create(
            university=self.uni_b, name="Dean B", designation=ContactDesignation.DEAN
        )
        self.course = course_ops.create_course(self.actor(self.csi), program=self.program,
                                               data={"code": "PY101", "title": "Python"})
        self.base = course_ops.upload_base_version(self.actor(self.csi), self.course,
                                                   artifact_url=gdoc("base-v1"))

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

    def share(self, university=None, *, pending=False):
        """Coordinator shares; the CSI Head approves unless ``pending``."""
        rollout = rollout_ops.share_course(
            self.actor(self.csi), course=self.course, term=self.term,
            universities=[university or self.uni_a],
        )[0]
        if pending:
            return rollout
        return rollout_ops.transition_rollout(self.actor(self.head), rollout,
                                              action="approve_share")

    def change_request(self, rollout, *, user=None, request_type=RequestType.SYLLABUS_EDIT,
                       **extra):
        return cr_ops.create_change_request(
            self.actor(user or self.csi), rollout=rollout, request_type=request_type,
            description="Please change something.", **extra,
        )

    def version(self, rollout, url=None, artifact_file=None):
        return course_ops.upload_rollout_version(
            self.actor(self.csi), rollout, artifact_file=artifact_file,
            artifact_url="" if artifact_file else url or gdoc("adapted"),
        )

    def send_for_review(self, change_request, version=None, *, pending=False):
        """Coordinator sends; the CSI Head approves unless ``pending``."""
        version = version or self.version(change_request.rollout)
        change_request = cr_ops.transition_change_request(
            self.actor(self.csi), change_request, action="send_for_review",
            resolved_in_version=version,
        )
        if pending:
            return change_request
        return cr_ops.transition_change_request(self.actor(self.head), change_request,
                                                action="approve_send")


def gdoc(name: str) -> str:
    return f"https://docs.google.com/document/d/{name}/edit"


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
