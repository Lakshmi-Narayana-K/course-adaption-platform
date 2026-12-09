"""Demo data covering every rollout status, change-request status and SLA state.

Everything is created through the interactors so the audit trail is realistic;
a few timestamps are then shifted with queryset updates to simulate elapsed time.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.test import override_settings
from django.utils import timezone

from adaptation.constants.enums import (
    ApprovalDecision,
    ApprovalType,
    CommunicationChannel,
    CommunicationEntryType,
    ContactDesignation,
    Priority,
    RequestSource,
    RequestType,
    Role,
    TeamCode,
    ValidationOutcome,
    Visibility,
)
from adaptation.domain.access_policy import build_actor
from adaptation.interactors import change_requests as crs
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.interactors.communications import post_communication
from adaptation.interactors.slots import upsert_slot
from adaptation.interactors.validations import submit_validation
from adaptation.models import (
    Campus,
    ChangeRequest,
    Program,
    Team,
    Term,
    University,
    UniversityContact,
    UserProfile,
    WorkingDayHoliday,
)

DEMO_PASSWORD = "demo1234"
TEAMS = {
    TeamCode.CSI_INFRA: "CSI & Infra",
    TeamCode.CONTENT: "Content",
    TeamCode.ACADEMIC_OPS: "Academic Ops",
    TeamCode.PROGRAM_OPS: "Program Ops",
    TeamCode.PARTNERSHIP: "Partnership",
    TeamCode.INSTRUCTORS: "Instructors",
}
COURSES = [
    ("PY101", "Python Programming", Decimal("60"),
     ["Basics", "Control Flow", "Functions", "OOP", "Files & Exceptions"]),
    ("DSA201", "Data Structures & Algorithms", Decimal("72"),
     ["Arrays", "Linked Lists", "Trees", "Graphs", "Dynamic Programming"]),
    ("WEB301", "Full Stack Web Development", Decimal("80"),
     ["HTML & CSS", "JavaScript", "React", "Node.js", "Deployment"]),
    ("DB201", "Database Management Systems", Decimal("48"),
     ["ER Modelling", "SQL", "Normalization", "Transactions"]),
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
        with override_settings(EMAIL_NOTIFICATIONS_ENABLED=False):
            self._seed_organisation()
            self._seed_users()
            self._seed_courses()
            self._seed_slots()
            self._seed_rollouts()
        self.stdout.write(self.style.SUCCESS(
            f"Seeded demo data. Log in as any demo_* user with password '{DEMO_PASSWORD}'."
        ))

    # ------------------------------------------------------------------ #
    # Organisation
    # ------------------------------------------------------------------ #

    def _seed_organisation(self):
        self.program = Program.objects.create(code="NIAT", name="NxtWave Institute of "
                                              "Advanced Technologies")
        self.teams = {code: Team.objects.create(code=code, name=name)
                      for code, name in TEAMS.items()}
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

        specs = [
            ("AUR", "Aurora University", "Hyderabad", True, False),
            ("MRU", "Malla Reddy University", "Hyderabad", True, True),
            ("CDU", "Chaitanya Deemed University", "Warangal", False, False),
            ("SVU", "Sri Venkateswara University", "Tirupati", True, False),
        ]
        self.universities = {}
        self.campuses = {}
        for code, name, location, portal, bos in specs:
            university = University.objects.create(
                program=self.program, code=code, name=name, location=location,
                portal_login_enabled=portal, requires_bos_approval=bos,
            )
            self.universities[code] = university
            self.campuses[code] = Campus.objects.create(
                university=university, name=f"{name} Main Campus", code="MAIN", location=location
            )
            for designation, person in (
                (ContactDesignation.DEAN, "Dean"),
                (ContactDesignation.DIRECTOR, "Director"),
                (ContactDesignation.ACADEMIC_TEAM, "Academic Coordinator"),
                (ContactDesignation.PM, "Program Manager"),
                (ContactDesignation.CO, "Campus Operations"),
            ):
                UniversityContact.objects.create(
                    university=university, campus=self.campuses[code],
                    name=f"{person} ({code})", designation=designation,
                    email=f"{designation}.{code.lower()}@example.edu",
                )

    def _user(self, username, first, last, role, *, team=None, university=None, campus=None):
        user = get_user_model().objects.create_user(
            username=username, password=DEMO_PASSWORD, first_name=first, last_name=last,
            email=f"{username}@example.com",
        )
        UserProfile.objects.create(
            user=user, role=role, team=self.teams.get(team) if team else None,
            program=self.program if role not in {Role.UNIVERSITY_USER,
                                                 Role.INSTRUCTOR_VALIDATOR} else None,
            university=university, campus=campus,
        )
        return user

    def _seed_users(self):
        self.csi = self._user("demo_csi", "Priya", "Sharma", Role.CSI_COORDINATOR,
                              team=TeamCode.CSI_INFRA)
        self.csi2 = self._user("demo_csi2", "Karthik", "Rao", Role.CSI_COORDINATOR,
                               team=TeamCode.CSI_INFRA)
        self.content = self._user("demo_content", "Ravi", "Kumar", Role.CONTENT,
                                  team=TeamCode.CONTENT)
        self._user("demo_academic_ops", "Sneha", "Reddy", Role.TEAM_MEMBER,
                   team=TeamCode.ACADEMIC_OPS)
        self._user("demo_program_ops", "Vikram", "Naidu", Role.TEAM_MEMBER,
                   team=TeamCode.PROGRAM_OPS)
        self._user("demo_partnership", "Anjali", "Menon", Role.TEAM_MEMBER,
                   team=TeamCode.PARTNERSHIP)
        self._user("demo_leadership", "Rahul", "Attuluri", Role.LEADERSHIP)

        self.university_users = {}
        for code in ("AUR", "MRU", "SVU"):
            university = self.universities[code]
            user = self._user(f"demo_univ_{code.lower()}", "Academic", f"Team {code}",
                              Role.UNIVERSITY_USER, university=university)
            contact = university.contacts.get(designation=ContactDesignation.ACADEMIC_TEAM)
            contact.user = user
            contact.has_portal_login = True
            contact.save()
            self.university_users[code] = user
        self.instructors = {
            code: self._user(f"demo_instructor_{code.lower()}", "Instructor", code,
                             Role.INSTRUCTOR_VALIDATOR, team=TeamCode.INSTRUCTORS,
                             university=self.universities[code], campus=self.campuses[code])
            for code in ("MRU", "CDU", "AUR")
        }
        for code, coordinator in (("AUR", self.csi), ("MRU", self.csi), ("CDU", self.csi2),
                                  ("SVU", self.csi2)):
            University.objects.filter(pk=self.universities[code].pk).update(
                default_coordinator=coordinator
            )
            self.universities[code].refresh_from_db()

        self.csi_actor = build_actor(self.csi)
        self.csi2_actor = build_actor(self.csi2)
        self.content_actor = build_actor(self.content)

    # ------------------------------------------------------------------ #
    # Courses, versions, slots
    # ------------------------------------------------------------------ #

    def _seed_courses(self):
        self.courses = {}
        self.base_versions = {}
        for code, title, hours, modules in COURSES:
            course = course_ops.create_course(self.content_actor, program=self.program, data={
                "code": code, "title": title, "base_content_hours": hours,
                "description": f"Base NIAT curriculum for {title}.",
                "modules_json": [{"name": module} for module in modules],
            })
            self.courses[code] = course
            self.base_versions[code] = course_ops.create_base_version(
                self.content_actor, course, version_label="v1.0", publish=True,
                artifact_url=f"https://docs.example.com/niat/{code.lower()}/v1.0",
                content_hours=hours, self_learning_hours=Decimal("12"),
                changelog="Initial NIAT base curriculum.",
            )
        course_ops.create_base_version(
            self.content_actor, self.courses["PY101"], version_label="v2.0", publish=False,
            artifact_url="https://docs.example.com/niat/py101/v2.0-draft",
            content_hours=Decimal("64"), changelog="Draft: adds async programming module.",
            parent_version=self.base_versions["PY101"],
        )

    def _seed_slots(self):
        slot_specs = [
            ("AUR", "PY101", "60", "60"), ("AUR", "DSA201", "64", "72"),
            ("AUR", "DB201", "40", "48"), ("MRU", "PY101", "56", "56"),
            ("MRU", "DSA201", "72", "70"), ("MRU", "WEB301", "80", "80"),
            ("CDU", "PY101", "60", "60"), ("CDU", "DSA201", "70", "72"),
            ("SVU", "PY101", "64", "60"), ("SVU", "DSA201", "72", "72"),
        ]
        for university, course, allotted, content in slot_specs:
            upsert_slot(self.csi_actor, university=self.universities[university],
                        course=self.courses[course], term=self.term,
                        data={"allotted_hours": Decimal(allotted),
                              "content_hours": Decimal(content),
                              "self_learning_hours": Decimal("10")})

    # ------------------------------------------------------------------ #
    # Rollouts and change requests
    # ------------------------------------------------------------------ #

    def _share(self, university, course, term=None, actor=None):
        actor = actor or self.csi_actor
        return rollout_ops.share_base_version(
            actor, base_version=self.base_versions[course], term=term or self.term,
            universities=[self.universities[university]],
        )[0]

    def _cr(self, rollout, actor, request_type, description, **extra):
        return crs.create_change_request(actor, rollout=rollout, request_type=request_type,
                                         description=description, **extra)

    def _move(self, change_request, actor, *actions, reason=""):
        for action in actions:
            change_request = crs.transition_change_request(actor, change_request, action=action,
                                                           reason=reason)
        return change_request

    def _transition(self, rollout, actor, action, reason="", on_behalf_of=""):
        return rollout_ops.transition_rollout(actor, rollout, action=action, reason=reason,
                                              on_behalf_of=on_behalf_of)

    def _shift(self, change_request, *, created_days_ago=None, due_in_hours=None,
               status_changed_days_ago=None, updated_days_ago=None):
        fields = {}
        if created_days_ago is not None:
            fields["created_at"] = self.now - timedelta(days=created_days_ago)
        if due_in_hours is not None:
            fields["sla_due_at"] = self.now + timedelta(hours=due_in_hours)
        if status_changed_days_ago is not None:
            fields["status_changed_at"] = self.now - timedelta(days=status_changed_days_ago)
        if updated_days_ago is not None:
            fields["updated_at"] = self.now - timedelta(days=updated_days_ago)
        ChangeRequest.objects.filter(pk=change_request.pk).update(**fields)

    def _adapt_and_resolve(self, rollout, change_requests, *, label, deviation="",
                           university_actor=None, resolver=None):
        """Content attaches an adapted version; CSI sends it; the university resolves."""
        version = course_ops.create_adapted_version(
            self.content_actor, rollout, version_label=label,
            artifact_url=f"https://docs.example.com/niat/{rollout.course.code.lower()}/"
                         f"{rollout.university.code.lower()}/{label}",
            content_hours=rollout.active_version.content_hours,
            changelog="Adapted for university requirements.",
            is_deviation_from_base=bool(deviation), deviation_summary=deviation,
            resolves_change_requests=change_requests,
        )
        for change_request in change_requests:
            change_request.refresh_from_db()
            change_request = self._move(change_request, self.content_actor, "mark_version_ready")
            change_request = self._move(change_request, self.csi_actor, "send_to_university")
            self._move(change_request, resolver or university_actor or self.csi_actor, "resolve")
        rollout.refresh_from_db()
        return version

    def _approve(self, rollout, *, bos=False, on_behalf_of=""):
        contact = rollout.university.contacts.get(designation=ContactDesignation.DEAN)
        rollout_ops.record_approval(
            self.csi_actor, rollout, approval_type=ApprovalType.UNIVERSITY_ACADEMIC,
            decision=ApprovalDecision.APPROVED, approver_contact=contact,
            evidence_url="https://mail.example.com/approval-thread", on_behalf_of=on_behalf_of,
            notes="Approved over email.",
        )
        if bos:
            rollout_ops.record_approval(
                self.csi_actor, rollout, approval_type=ApprovalType.BOS,
                decision=ApprovalDecision.APPROVED, approver_name="Board of Studies",
                evidence_url="https://docs.example.com/bos-minutes.pdf",
                notes="BOS meeting minutes attached.",
            )
        return self._transition(rollout, self.csi_actor, "approve")

    def _seed_rollouts(self):
        aur_actor = build_actor(self.university_users["AUR"])
        mru_actor = build_actor(self.university_users["MRU"])
        svu_actor = build_actor(self.university_users["SVU"])

        # BASE_SHARED
        self._share("AUR", "PY101")
        self._share("SVU", "WEB301", term=self.next_term, actor=self.csi2_actor)

        # IN_REVIEW with requests in every open status and SLA state
        aur_dsa = self._share("AUR", "DSA201")
        logged = self._cr(aur_dsa, aur_actor, RequestType.SYLLABUS_ADDITION,
                          "Add a module on competitive programming basics.",
                          target_module_or_topic="Graphs", priority=Priority.HIGH)
        breached = self._cr(aur_dsa, self.csi_actor, RequestType.SYLLABUS_EDIT,
                            "Replace Dynamic Programming examples with university-specific "
                            "problem sets.", target_module_or_topic="Dynamic Programming",
                            source=RequestSource.PM_CO, on_behalf_of="Program Manager (AUR)")
        self._shift(breached, created_days_ago=8, due_in_hours=-120, updated_days_ago=7,
                    status_changed_days_ago=8)
        at_risk = self._cr(aur_dsa, aur_actor, RequestType.CLARIFICATION,
                           "Clarify assessment weightage for the Trees module.",
                           target_module_or_topic="Trees")
        at_risk = self._move(at_risk, self.csi_actor, "route_to_content")
        crs.update_change_request(self.csi_actor, at_risk, {"assigned_content": self.content})
        self._shift(at_risk, created_days_ago=2, due_in_hours=4)
        ready = self._cr(aur_dsa, aur_actor, RequestType.SYLLABUS_DELETION,
                         "Drop the Linked Lists lab; covered in the bridge course.",
                         target_module_or_topic="Linked Lists")
        ready = self._move(ready, self.csi_actor, "route_to_content")
        course_ops.create_adapted_version(
            self.content_actor, aur_dsa, version_label="v1.1",
            artifact_url="https://docs.example.com/niat/dsa201/aur/v1.1",
            content_hours=Decimal("68"), changelog="Removed Linked Lists lab.",
            resolves_change_requests=[ready],
        )
        ready.refresh_from_db()
        ready = self._move(ready, self.content_actor, "mark_version_ready")
        sent = self._cr(aur_dsa, aur_actor, RequestType.MODULE_SUBJECT_CHANGE,
                        "Rename Arrays module to 'Linear Data Structures'.",
                        target_module_or_topic="Arrays")
        sent = self._move(sent, self.csi_actor, "route_to_content")
        aur_dsa.refresh_from_db()
        course_ops.create_adapted_version(
            self.content_actor, aur_dsa, version_label="v1.2",
            artifact_url="https://docs.example.com/niat/dsa201/aur/v1.2",
            content_hours=Decimal("68"), changelog="Renamed Arrays module.",
            resolves_change_requests=[sent],
        )
        sent.refresh_from_db()
        sent = self._move(sent, self.content_actor, "mark_version_ready")
        sent = self._move(sent, self.csi_actor, "send_to_university")
        post_communication(self.csi_actor, change_request=sent, visibility=Visibility.EXTERNAL,
                           body="Updated version v1.2 is ready for your review.")
        post_communication(aur_actor, change_request=sent, visibility=Visibility.EXTERNAL,
                           body="Thanks, our academic committee will review this week.")
        post_communication(self.csi_actor, change_request=logged,
                           body="Checking with content whether this fits the slot.")
        post_communication(
            self.csi_actor, change_request=breached,
            entry_type=CommunicationEntryType.INTERACTION_LOG, channel=CommunicationChannel.CALL,
            participants_text="Program Manager (AUR), Priya Sharma",
            contacts=[aur_dsa.university.contacts.get(designation=ContactDesignation.PM)],
            body="Call: PM confirmed the new problem sets must align with their internal exams.",
            occurred_at=self.now - timedelta(days=7),
        )
        self._shift(breached, updated_days_ago=7)

        # IN_REVIEW with slot feasibility, declined, withdrawn and on-hold requests
        aur_db = self._share("AUR", "DB201")
        self._cr(aur_db, self.csi_actor, RequestType.SLOT_FEASIBILITY,
                 "Only 40 hours are allotted; content needs 48.", current_hours=Decimal("48"),
                 proposed_hours=Decimal("40"), proposed_classroom_hours=Decimal("32"),
                 proposed_self_learning_hours=Decimal("8"), source=RequestSource.CSI)
        mru_web = self._share("MRU", "WEB301")
        declined = self._cr(mru_web, mru_actor, RequestType.CURRICULUM_DEVIATION,
                            "Replace React with Angular.", target_module_or_topic="React")
        self._move(declined, self.csi_actor, "decline",
                   reason="React is a program-wide standard; cannot deviate.")
        withdrawn = self._cr(mru_web, mru_actor, RequestType.OTHER,
                             "Add an extra deployment workshop.")
        self._move(withdrawn, mru_actor, "withdraw", reason="Handled via a separate workshop.")
        on_hold = self._cr(mru_web, self.csi_actor, RequestType.SYLLABUS_ADDITION,
                           "Add a Next.js module.", target_module_or_topic="React",
                           source=RequestSource.INSTRUCTOR)
        self._move(on_hold, self.csi_actor, "hold",
                   reason="Waiting for the 2027 curriculum review.")

        # ADOPTED_AS_IS
        aur_web = self._share("AUR", "WEB301")
        self._transition(aur_web, aur_actor, "adopt_as_is")

        # UNIVERSITY_APPROVED (adapted version with deviation, BOS recorded)
        mru_py = self._share("MRU", "PY101")
        resolved = self._cr(mru_py, mru_actor, RequestType.SYLLABUS_ADDITION,
                            "Add a data analysis module with pandas.",
                            target_module_or_topic="Files & Exceptions")
        resolved_late = self._cr(mru_py, mru_actor, RequestType.SYLLABUS_EDIT,
                                 "Extend OOP with design patterns.",
                                 target_module_or_topic="OOP")
        for change_request in (resolved, resolved_late):
            self._move(change_request, self.csi_actor, "route_to_content")
        self._adapt_and_resolve(
            mru_py, [resolved, resolved_late], label="v1.1", university_actor=mru_actor,
            deviation="Adds a pandas module and design patterns beyond the NIAT base.",
        )
        self._shift(resolved, created_days_ago=1)
        self._shift(resolved_late, created_days_ago=6, due_in_hours=-72)
        self._approve(mru_py, bos=True)

        # INSTRUCTOR_VALIDATION
        mru_dsa = self._share("MRU", "DSA201")
        self._transition(mru_dsa, mru_actor, "adopt_as_is")
        self._transition(mru_dsa, self.csi_actor, "send_to_validation")

        # CHANGES_NEEDED (portal disabled: CSI acts on behalf of the university)
        cdu_py = self._share("CDU", "PY101", actor=self.csi2_actor)
        self._transition(cdu_py, self.csi_actor, "adopt_as_is",
                         on_behalf_of="Dean (CDU)", reason="Dean confirmed over phone.")
        self._transition(cdu_py, self.csi_actor, "send_to_validation")
        submit_validation(build_actor(self.instructors["CDU"]), cdu_py,
                          outcome=ValidationOutcome.CHANGES_NEEDED,
                          notes="Lab exercises reference tools not installed on campus.")

        # CONFLICT_REVIEW
        cdu_dsa = self._share("CDU", "DSA201", actor=self.csi2_actor)
        conflict_cr = self._cr(cdu_dsa, self.csi_actor, RequestType.SYLLABUS_EDIT,
                               "University wants Graphs moved before Trees.",
                               source=RequestSource.UNIVERSITY, on_behalf_of="Director (CDU)")
        self._move(conflict_cr, self.csi_actor, "route_to_content")
        self._adapt_and_resolve(cdu_dsa, [conflict_cr], label="v1.1")
        self._approve(cdu_dsa, on_behalf_of="Dean (CDU)")
        self._transition(cdu_dsa, self.csi_actor, "send_to_validation")
        submit_validation(build_actor(self.instructors["CDU"]), cdu_dsa,
                          outcome=ValidationOutcome.CONFLICT_WITH_APPROVAL,
                          notes="Graphs before Trees breaks prerequisite order.")

        # VALIDATED (instructor validation skipped)
        svu_py = self._share("SVU", "PY101", actor=self.csi2_actor)
        self._transition(svu_py, svu_actor, "adopt_as_is")
        self._transition(svu_py, self.csi_actor, "skip_validation",
                         reason="Same content validated by SVU instructors last term.")

        # CLOSED (full checklist)
        svu_dsa = self._share("SVU", "DSA201", actor=self.csi2_actor)
        met_late = self._cr(svu_dsa, svu_actor, RequestType.CLARIFICATION,
                            "Confirm the mid-term project scope.")
        self._move(met_late, self.csi_actor, "route_to_content")
        self._adapt_and_resolve(svu_dsa, [met_late], label="v1.1", university_actor=svu_actor)
        self._shift(met_late, created_days_ago=3)
        self._approve(svu_dsa)
        self._transition(svu_dsa, self.csi_actor, "send_to_validation")
        submit_validation(self.csi_actor, svu_dsa, outcome=ValidationOutcome.APPROVED,
                          notes="Validated with the SVU instructor panel.")
        svu_dsa.refresh_from_db()
        rollout_ops.update_rollout(self.csi_actor, svu_dsa, {
            "checklist_syllabus_aligned": True,
            "checklist_changes_implemented": True,
            "checklist_approvals_received": True,
            "checklist_course_links_available": True,
            "course_links_json": [{"label": "LMS course",
                                   "url": "https://lms.example.com/svu/dsa201"}],
        })
        self._transition(svu_dsa, self.csi_actor, "close")
