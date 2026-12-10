"""Demo data covering every rollout status, change-request status and SLA state.

Everything is created through the interactors so the audit trail is realistic;
a few timestamps are then shifted with queryset updates to simulate elapsed time.
"""

from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from adaptation.constants.enums import (
    AWAITING_HEAD_REQUEST_STATUSES,
    UNRELEASED_ROLLOUT_STATUSES,
    CommunicationChannel,
    CommunicationEntryType,
    ContactDesignation,
    Priority,
    RequestType,
    Role,
)
from adaptation.domain.access_policy import build_actor
from adaptation.interactors import change_requests as crs
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.interactors.communications import post_communication
from adaptation.management.demo_documents import build_course_document
from adaptation.models import (
    ChangeRequest,
    Notification,
    Program,
    Term,
    University,
    UniversityContact,
    UserProfile,
    WorkingDayHoliday,
)
from adaptation.storages.artifact_storage import DOCX_CONTENT_TYPE

DEMO_PASSWORD = "demo1234"
COURSES = [
    ("PY101", "Python Programming"),
    ("DSA201", "Data Structures & Algorithms"),
    ("WEB301", "Full Stack Web Development"),
    ("DB201", "Database Management Systems"),
]
UNIVERSITIES = [
    ("AUR", "Aurora University", "Hyderabad", True),
    ("MRU", "Malla Reddy University", "Hyderabad", True),
    ("CDU", "Chaitanya Deemed University", "Warangal", False),
    ("SVU", "Sri Venkateswara University", "Tirupati", True),
]


class Command(BaseCommand):
    help = "Seed demo data for the Course Adaptation platform."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="Flush the database before seeding.")

    def handle(self, *args, **options):
        if options["reset"]:
            call_command("flush", interactive=False, verbosity=0)
        if Program.objects.filter(code="NIAT").exists():
            self.stdout.write(self.style.WARNING(
                "Demo data already exists. Re-run with --reset to start fresh."
            ))
            return
        self.now = timezone.now()
        self._seed_organisation()
        self._seed_users()
        self._seed_courses()
        self._seed_rollouts()
        Notification.objects.exclude(
            Q(rollout__status__in=UNRELEASED_ROLLOUT_STATUSES)
            | Q(change_request__status__in=AWAITING_HEAD_REQUEST_STATUSES)
        ).update(read_at=self.now)
        self.stdout.write(self.style.SUCCESS(
            f"Seeded demo data. Log in as any demo_* user with password '{DEMO_PASSWORD}'."
        ))

    # ------------------------------------------------------------------ #
    # Organisation and people
    # ------------------------------------------------------------------ #

    def _seed_organisation(self):
        self.program = Program.objects.create(
            code="NIAT", name="NxtWave Institute of Advanced Technologies"
        )
        self.term = Term.objects.create(program=self.program, code="2026-ODD",
                                        name="2026 Odd Semester", start_date=date(2026, 7, 1),
                                        end_date=date(2026, 12, 20))
        self.next_term = Term.objects.create(program=self.program, code="2027-EVEN",
                                             name="2027 Even Semester",
                                             start_date=date(2027, 1, 5),
                                             end_date=date(2027, 5, 31))
        for holiday_date, name in ((date(2026, 12, 25), "Christmas"),
                                   (date(2027, 1, 26), "Republic Day")):
            WorkingDayHoliday.objects.create(date=holiday_date, name=name, program=self.program)

        self.universities = {}
        for code, name, location, portal in UNIVERSITIES:
            university = University.objects.create(
                program=self.program, code=code, name=name, location=location,
                portal_login_enabled=portal,
            )
            self.universities[code] = university
            for designation, person in (
                (ContactDesignation.DEAN, "Dean"),
                (ContactDesignation.DIRECTOR, "Director"),
                (ContactDesignation.ACADEMIC_TEAM, "Academic Coordinator"),
                (ContactDesignation.PM, "Program Manager"),
            ):
                UniversityContact.objects.create(
                    university=university, name=f"{person} ({code})", designation=designation,
                    email=f"{designation}.{code.lower()}@example.edu",
                )

    def _user(self, username, first, last, role, *, university=None):
        user = get_user_model().objects.create_user(
            username=username, password=DEMO_PASSWORD, first_name=first, last_name=last,
            email=f"{username}@example.com",
        )
        UserProfile.objects.create(
            user=user, role=role, university=university,
            program=None if university else self.program,
        )
        return user

    def _seed_users(self):
        self.csi = self._user("demo_csi", "Priya", "Sharma", Role.CSI_COORDINATOR)
        self.csi2 = self._user("demo_csi2", "Karthik", "Rao", Role.CSI_COORDINATOR)
        self.head = self._user("demo_csi_head", "Anitha", "Reddy", Role.CSI_HEAD)
        self._user("demo_leadership", "Rahul", "Attuluri", Role.LEADERSHIP)
        self.univ = {}
        for code in ("AUR", "MRU", "SVU"):
            university = self.universities[code]
            user = self._user(f"demo_univ_{code.lower()}", "Academic", f"Team {code}",
                              Role.UNIVERSITY_USER, university=university)
            UniversityContact.objects.filter(
                university=university, designation=ContactDesignation.ACADEMIC_TEAM
            ).update(user=user, has_portal_login=True)
            self.univ[code] = build_actor(user)
        for code, coordinator in (("AUR", self.csi), ("MRU", self.csi), ("CDU", self.csi2),
                                  ("SVU", self.csi2)):
            University.objects.filter(pk=self.universities[code].pk).update(
                default_coordinator=coordinator
            )
            self.universities[code].refresh_from_db()
        self.csi_actor = build_actor(self.csi)
        self.csi2_actor = build_actor(self.csi2)
        self.head_actor = build_actor(self.head)

    def _document(self, course, version_name, audience, changes, extra_modules):
        content = build_course_document(
            course_code=course.code, course_title=course.title, version_name=version_name,
            audience=audience, changes=changes, extra_modules=extra_modules,
        )
        owner = "NIAT" if version_name.startswith("Base") else audience.split()[-1]
        filename = f"{course.code}-{owner}-{version_name.replace(' ', '-')}.docx"
        return SimpleUploadedFile(filename, content, content_type=DOCX_CONTENT_TYPE)

    def _seed_courses(self):
        self.courses = {}
        self.base_modules = {}
        self.rollout_changes = {}
        for code, title in COURSES:
            course = course_ops.create_course(self.csi_actor, program=self.program, data={
                "code": code, "title": title,
                "description": f"Base NIAT curriculum for {title}.",
            })
            self.base_modules[code] = []
            course_ops.upload_base_version(
                self.csi_actor, course, notes="Initial NIAT base curriculum.",
                artifact_file=self._document(course, "Base v1", "NIAT base curriculum", [], []),
            )
            self.courses[code] = course
        self.base_modules["WEB301"] = [
            ("Deployment & CI", ["Docker basics", "CI pipelines", "Deploying to the cloud"]),
        ]
        course_ops.upload_base_version(
            self.csi_actor, self.courses["WEB301"], notes="Adds a deployment and CI module.",
            artifact_file=self._document(self.courses["WEB301"], "Base v2",
                                         "NIAT base curriculum",
                                         ["Adds a deployment and CI module."],
                                         self.base_modules["WEB301"]),
        )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def _share(self, university, course, *, term=None, actor=None, pending=False):
        rollout = rollout_ops.share_course(
            actor or self.csi_actor, course=self.courses[course], term=term or self.term,
            universities=[self.universities[university]],
        )[0]
        if pending:
            return rollout
        return rollout_ops.transition_rollout(self.head_actor, rollout, action="approve_share")

    def _request(self, rollout, actor, request_type, description, **extra):
        return crs.create_change_request(actor, rollout=rollout, request_type=request_type,
                                         description=description, **extra)

    def _version(self, rollout, notes):
        rollout.refresh_from_db()
        number = rollout.versions.count() + 1
        changes = self.rollout_changes.setdefault(rollout.pk, [])
        changes.append(notes)
        university = rollout.university
        document = self._document(
            rollout.course, f"v{number}", f"Adapted for {university.code}", list(changes),
            [*self.base_modules[rollout.course.code],
             (f"{university.name} additions", list(changes))],
        )
        return course_ops.upload_rollout_version(self.csi_actor, rollout, notes=notes,
                                                 artifact_file=document)

    def _send(self, change_request, version, *, pending=False):
        change_request = crs.transition_change_request(self.csi_actor, change_request,
                                                       action="send_for_review",
                                                       resolved_in_version=version)
        if pending:
            return change_request
        return self._act(change_request, self.head_actor, "approve_send")

    def _act(self, change_request, actor, action, reason=""):
        return crs.transition_change_request(actor, change_request, action=action,
                                             reason=reason)

    def _age(self, change_request, *, created_days_ago, due_in_hours=None,
             finished_days_ago=None, updated_days_ago=None):
        created = self.now - timedelta(days=created_days_ago)
        fields = {
            "created_at": created,
            "sla_due_at": self.now + timedelta(hours=due_in_hours)
            if due_in_hours is not None else created + timedelta(days=2),
        }
        if finished_days_ago is not None:
            fields["status_changed_at"] = self.now - timedelta(days=finished_days_ago)
        if updated_days_ago is not None:
            fields["updated_at"] = self.now - timedelta(days=updated_days_ago)
        ChangeRequest.objects.filter(pk=change_request.pk).update(**fields)

    # ------------------------------------------------------------------ #
    # Rollouts
    # ------------------------------------------------------------------ #

    def _seed_rollouts(self):
        aur, mru, svu = self.univ["AUR"], self.univ["MRU"], self.univ["SVU"]

        # SHARED
        self._share("AUR", "PY101")
        self._share("SVU", "WEB301", term=self.next_term, actor=self.csi2_actor)

        # IN_REVIEW: every open-request state and SLA state
        aur_dsa = self._share("AUR", "DSA201")
        logged = self._request(aur_dsa, aur, RequestType.SYLLABUS_ADDITION,
                               "Add a module on competitive programming basics.",
                               target_module_or_topic="Graphs", priority=Priority.HIGH)
        breached = self._request(aur_dsa, self.csi_actor, RequestType.SYLLABUS_EDIT,
                                 "Replace Dynamic Programming examples with university-specific "
                                 "problem sets.", target_module_or_topic="Dynamic Programming",
                                 on_behalf_of="Program Manager (AUR)")
        at_risk = self._request(aur_dsa, aur, RequestType.CLARIFICATION,
                                "Clarify assessment weightage for the Trees module.",
                                target_module_or_topic="Trees")
        sent = self._request(aur_dsa, aur, RequestType.MODULE_SUBJECT_CHANGE,
                             "Rename Arrays module to 'Linear Data Structures'.",
                             target_module_or_topic="Arrays")
        sent = self._send(sent, self._version(aur_dsa, "Renamed the Arrays module."))
        rejected = self._request(aur_dsa, aur, RequestType.SYLLABUS_DELETION,
                                 "Drop the Graphs module entirely.",
                                 target_module_or_topic="Graphs")
        rejected = self._act(rejected, self.csi_actor, "reject",
                             reason="Graphs is a program-wide prerequisite for DSA202.")
        self._act(rejected, self.head_actor, "approve_rejection")
        post_communication(self.csi_actor, change_request=sent,
                           body="v1 with the renamed module is ready for your review.")
        post_communication(aur, change_request=sent,
                           body="Thanks, our academic committee will review this week.")
        post_communication(self.csi_actor, change_request=logged,
                           body="Checking whether this fits in the existing Graphs slot.")
        post_communication(
            self.csi_actor, change_request=breached,
            entry_type=CommunicationEntryType.INTERACTION_LOG, channel=CommunicationChannel.CALL,
            participants_text="Program Manager (AUR), Priya Sharma",
            contacts=[aur_dsa.university.contacts.get(designation=ContactDesignation.PM)],
            body="Call: PM confirmed the new problem sets must align with their internal exams.",
            occurred_at=self.now - timedelta(days=6),
        )
        self._age(logged, created_days_ago=0, due_in_hours=40)
        self._age(breached, created_days_ago=8, due_in_hours=-100, updated_days_ago=6)
        self._age(at_risk, created_days_ago=2, due_in_hours=4)
        self._age(sent, created_days_ago=3)
        self._age(rejected, created_days_ago=12, finished_days_ago=11)

        # Waiting for the CSI Head
        pending_send = self._request(aur_dsa, aur, RequestType.SYLLABUS_EDIT,
                                     "Use C++ instead of Python for all code examples.",
                                     target_module_or_topic="Sorting")
        pending_send = self._send(pending_send,
                                  self._version(aur_dsa, "Switched code examples to C++."),
                                  pending=True)
        self._age(pending_send, created_days_ago=1, due_in_hours=30)
        self._share("MRU", "DB201", pending=True)
        sent_back = self._share("SVU", "DB201", actor=self.csi2_actor, pending=True)
        rollout_ops.transition_rollout(self.head_actor, sent_back, action="send_back_share",
                                       note="SVU's DB lab is not ready this term; share next term.")

        aur_db = self._share("AUR", "DB201")
        self._request(aur_db, self.csi_actor, RequestType.HOURS_CHANGE,
                      "Only 40 hours are allotted; the base course needs 48.",
                      target_module_or_topic="Transactions", on_behalf_of="Dean (AUR)")

        # IN_REVIEW: the university asked for more changes once
        mru_web = self._share("MRU", "WEB301")
        reworked = self._request(mru_web, mru, RequestType.SYLLABUS_ADDITION,
                                 "Add a Next.js module after React.",
                                 target_module_or_topic="React")
        reworked = self._send(reworked, self._version(mru_web, "Added a Next.js module."))
        reworked = self._act(reworked, mru, "request_changes",
                             reason="Please add server components to the Next.js module.")
        self._age(reworked, created_days_ago=5, due_in_hours=20)
        dropped = self._request(mru_web, mru, RequestType.SYLLABUS_DELETION,
                                "Remove the CSS layout module.", target_module_or_topic="CSS")
        dropped = self._act(dropped, self.csi_actor, "reject",
                            reason="CSS layout is required for the React module that follows.")
        self._age(dropped, created_days_ago=1, due_in_hours=36)

        cdu_dsa = self._share("CDU", "DSA201", actor=self.csi2_actor)
        cdu_request = self._request(cdu_dsa, self.csi2_actor, RequestType.SYLLABUS_EDIT,
                                    "University wants Graphs taught before Trees.",
                                    on_behalf_of="Director (CDU)")
        post_communication(
            self.csi2_actor, change_request=cdu_request,
            entry_type=CommunicationEntryType.INTERACTION_LOG,
            channel=CommunicationChannel.MEETING, participants_text="Director (CDU), Karthik Rao",
            body="Meeting: Director agreed to review the prerequisite order with faculty.",
        )

        # APPROVED as-is by the university
        aur_web = self._share("AUR", "WEB301")
        rollout_ops.transition_rollout(aur, aur_web, action="approve",
                                       note="Adopting the base course as-is.")

        # APPROVED after two requests and two versions (one resolved late)
        mru_py = self._share("MRU", "PY101")
        on_time = self._request(mru_py, mru, RequestType.SYLLABUS_ADDITION,
                                "Add a data analysis module with pandas.",
                                target_module_or_topic="Files & Exceptions")
        late = self._request(mru_py, mru, RequestType.SYLLABUS_EDIT,
                             "Extend OOP with design patterns.", target_module_or_topic="OOP")
        first = self._version(mru_py, "Added a pandas module.")
        self._act(self._send(on_time, first), mru, "accept")
        second = self._version(mru_py, "Extended OOP with design patterns.")
        self._act(self._send(late, second), mru, "accept")
        self._age(on_time, created_days_ago=35, finished_days_ago=34)
        self._age(late, created_days_ago=24, due_in_hours=-24 * 22, finished_days_ago=18)
        rollout_ops.transition_rollout(mru, mru_py, action="approve",
                                       note="Approved by the academic committee.")

        # APPROVED on behalf of a university without portal access
        cdu_py = self._share("CDU", "PY101", actor=self.csi2_actor)
        rollout_ops.transition_rollout(self.csi2_actor, cdu_py, action="approve",
                                       note="Dean confirmed over phone.",
                                       on_behalf_of="Dean (CDU)")

        # LIVE
        svu_py = self._share("SVU", "PY101", actor=self.csi2_actor)
        rollout_ops.transition_rollout(svu, svu_py, action="approve")
        rollout_ops.transition_rollout(self.head_actor, svu_py, action="go_live")

        svu_dsa = self._share("SVU", "DSA201", actor=self.csi2_actor)
        scope = self._request(svu_dsa, svu, RequestType.CLARIFICATION,
                              "Confirm the mid-term project scope.")
        scope = self._send(scope, self._version(svu_dsa, "Clarified the mid-term project."))
        self._act(scope, svu, "accept")
        self._age(scope, created_days_ago=17, finished_days_ago=16)
        rollout_ops.transition_rollout(svu, svu_dsa, action="approve")
        rollout_ops.transition_rollout(self.head_actor, svu_dsa, action="go_live")

        for weeks_ago, topic in ((9, "Trees"), (6, "Sorting"), (4, "Hashing")):
            extra = self._request(mru_web, mru, RequestType.CLARIFICATION,
                                  f"Clarify the {topic} lab rubric.",
                                  target_module_or_topic=topic)
            extra = self._send(extra, self._version(mru_web, f"Clarified the {topic} rubric."))
            self._act(extra, mru, "accept")
            self._age(extra, created_days_ago=weeks_ago * 7,
                      finished_days_ago=weeks_ago * 7 - 1)
