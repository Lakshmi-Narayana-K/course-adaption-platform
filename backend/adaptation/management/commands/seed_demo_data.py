"""Demo data covering every rollout status, a revision loop and every edit-SLA state.

Everything is created through the interactors so the audit trail is realistic;
a few timestamps are then shifted with queryset updates to simulate elapsed time.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from adaptation.constants.enums import (
    UNIVERSITY_ROLES,
    CommunicationChannel,
    CommunicationEntryType,
    ContactDesignation,
    ContentStage,
    Role,
    RolloutStatus,
)
from adaptation.domain.access_policy import build_actor
from adaptation.interactors import batches as batch_ops
from adaptation.interactors import bos_delivery
from adaptation.interactors import calendars as calendar_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors import platform_admin as platform_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.interactors.common import edits_due_at
from adaptation.interactors.communications import post_communication
from adaptation.management.demo_documents import build_course_document
from adaptation.models import (
    AuditLog,
    Batch,
    ContentTeam,
    CourseRollout,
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
    ("CDU", "Chaitanya Deemed University", "Warangal", True),
    ("SVU", "Sri Venkateswara University", "Tirupati", True),
]
ACADEMIC_HEADS = {
    "AUR": ("Meera", "Iyer"),
    "MRU": ("Suresh", "Kumar"),
    "SVU": ("Lakshmi", "Narayana"),
    "CDU": ("Ravi", "Teja"),
}
WAITING_ON_RECIPIENT = (
    Q(recipient__profile__role=Role.CSI_ADMIN, rollout__status=RolloutStatus.AWAITING_CSI_HEAD)
    | Q(recipient__profile__role=Role.CSI_MEMBER, rollout__status__in=(
        RolloutStatus.PREPARING_FOR_UNIVERSITY, RolloutStatus.CHANGES_REQUESTED_BY_CSI_HEAD,
        RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY, RolloutStatus.APPROVED_BY_UNIVERSITY,
        RolloutStatus.CSI_SEQUENCE_REVIEW))
    | Q(recipient__profile__role=Role.CONTENT_TEAM, rollout__status=RolloutStatus.WITH_CONTENT_TEAM)
    | Q(recipient__profile__role=Role.PROGRAM_OPS, rollout__status=RolloutStatus.WITH_PROGRAM_OPS)
    | Q(recipient__profile__role__in=UNIVERSITY_ROLES,
        rollout__status=RolloutStatus.AWAITING_UNIVERSITY_REVIEW)
    | Q(recipient__profile__role=Role.CSI_ADMIN, rollout__isnull=True,
        audit_log__event_type__in=("base_version_submitted", "course_edit_proposed"))
)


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
        self._seed_batches()
        self._seed_courses()
        self._seed_batch_curriculum()
        self._seed_rollouts()
        self._seed_archived_test_course()
        self._seed_head_reviews()
        Notification.objects.exclude(WAITING_ON_RECIPIENT).update(read_at=self.now)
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
        for uni_idx, (code, name, location, portal) in enumerate(UNIVERSITIES, start=1):
            university = University.objects.create(
                program=self.program, code=code, name=name, location=location,
                portal_login_enabled=portal,
            )
            self.universities[code] = university
            for contact_idx, (designation, person) in enumerate((
                (ContactDesignation.DEAN, "Dean"),
                (ContactDesignation.DIRECTOR, "Director"),
                (ContactDesignation.ACADEMIC_TEAM, "Academic Coordinator"),
                (ContactDesignation.PM, "Program Manager"),
            ), start=1):
                UniversityContact.objects.create(
                    university=university, name=f"{person} ({code})", designation=designation,
                    email=f"{designation}.{code.lower()}@example.edu",
                    phone=f"+91 98490 {uni_idx:02d}{contact_idx:03d}",
                )

    def _user(self, username, first, last, role, *, university=None, staff=False):
        user = get_user_model().objects.create_user(
            username=username, password=DEMO_PASSWORD, first_name=first, last_name=last,
            email=f"{username}@example.com", is_staff=staff, is_superuser=staff,
        )
        UserProfile.objects.create(
            user=user, role=role, university=university,
            program=None if university else self.program,
        )
        return user

    def _seed_users(self):
        self.head = self._user("demo_csi_head", "Anitha", "Reddy", Role.CSI_ADMIN)
        self.csi = self._user("demo_csi", "Priya", "Sharma", Role.CSI_MEMBER)
        self.csi2 = self._user("demo_csi2", "Karthik", "Rao", Role.CSI_MEMBER)
        self.platform_admin = self._user(
            "demo_platform_admin", "Rahul", "Attuluri", Role.PLATFORM_ADMIN, staff=True,
        )
        self.platform_actor = build_actor(self.platform_admin)
        deepa = self._user("demo_content", "Deepa", "Menon", Role.CONTENT_TEAM)
        vikram = self._user("demo_content2", "Vikram", "Nair", Role.CONTENT_TEAM)
        sanjay = self._user("demo_program_ops", "Sanjay", "Kulkarni", Role.PROGRAM_OPS)
        self.content_actor = build_actor(deepa)
        self.content2_actor = build_actor(vikram)
        self.program_ops_actor = build_actor(sanjay)
        self.python_team = ContentTeam.objects.create(program=self.program,
                                                      name="Python & Databases Content Team")
        self.python_team.members.add(deepa)
        self.web_team = ContentTeam.objects.create(program=self.program,
                                                   name="Web & DSA Content Team")
        self.web_team.members.add(vikram)
        self.university_actors = {}
        for code, (first, last) in ACADEMIC_HEADS.items():
            user = self._user(f"demo_univ_{code.lower()}", first, last, Role.UNIVERSITY_ADMIN,
                              university=self.universities[code])
            self.university_actors[code] = build_actor(user)
            dean_contact = UniversityContact.objects.filter(
                university=self.universities[code], designation=ContactDesignation.DEAN,
            ).first()
            if dean_contact:
                dean_contact.name = f"{first} {last}"
                dean_contact.email = user.email
                dean_contact.has_portal_login = True
                dean_contact.user = user
                dean_contact.save(update_fields=["name", "email", "has_portal_login", "user", "updated_at"])
        self.aur_member = build_actor(self._user(
            "demo_univ_aur_faculty", "Arjun", "Varma", Role.UNIVERSITY_MEMBER,
            university=self.universities["AUR"],
        ))
        self.instructor = self._user("demo_instructor_ops", "Divya", "Krishnan", Role.INSTRUCTOR_OPS)
        self.instructor.profile.assigned_universities.set([
            self.universities["AUR"], self.universities["SVU"],
        ])
        self.instructor_actor = build_actor(self.instructor)
        self.head_actor = build_actor(self.head)
        self.csi_actor = build_actor(self.csi)
        self.csi2_actor = build_actor(self.csi2)
        for index, university in enumerate(self.universities.values()):
            university.default_coordinator = self.csi if index % 2 == 0 else self.csi2
            university.save(update_fields=["default_coordinator"])

    # ------------------------------------------------------------------ #
    # Courses and base versions
    # ------------------------------------------------------------------ #

    def _document(self, course, version_name, audience, changes, extra_modules):
        content = build_course_document(
            course_code=course.code, course_title=course.title, version_name=version_name,
            audience=audience, changes=changes, extra_modules=extra_modules,
        )
        owner = "NIAT" if version_name.startswith("Base") else audience.split()[-1]
        filename = f"{course.code}-{owner}-{version_name.replace(' ', '-')}.docx"
        return SimpleUploadedFile(filename, content, content_type=DOCX_CONTENT_TYPE)

    COURSE_LTP = {
        "PY101": {"credits": Decimal("4.0"), "lecture_classes_per_week": 2,
                  "tutorial_classes_per_week": 1, "practice_classes_per_week": 2},
        "DSA201": {"credits": Decimal("4.0"), "lecture_classes_per_week": 2,
                   "tutorial_classes_per_week": 1, "practice_classes_per_week": 2},
        "WEB301": {"credits": Decimal("3.0"), "lecture_classes_per_week": 1,
                   "tutorial_classes_per_week": 1, "practice_classes_per_week": 2},
        "DB201": {"credits": Decimal("2.5"), "lecture_classes_per_week": 2,
                  "tutorial_classes_per_week": 0, "practice_classes_per_week": 1},
    }

    UNIVERSITY_CALENDARS = {
        "AUR": {"start_date": date(2026, 7, 13), "end_date": date(2026, 11, 20),
                "teaching_days_per_week": 5, "exam_prep_days": 10, "excluded_days": 5,
                "buffer_slots": 4, "notes": "5-day teaching week with 2 mid-sem exam breaks."},
        "CDU": {"start_date": date(2026, 7, 20), "end_date": date(2026, 11, 14),
                "teaching_days_per_week": 6, "exam_prep_days": 14, "excluded_days": 6,
                "buffer_slots": 5,
                "notes": "6-day Mon–Sat calendar; 5 buffer slots approved by Dean."},
        "MRU": {"start_date": date(2026, 8, 3), "end_date": date(2026, 11, 27),
                "teaching_days_per_week": 5, "exam_prep_days": 12, "excluded_days": 4,
                "buffer_slots": 3, "notes": "Late August intake; tight odd-semester window."},
        "SVU": {"start_date": date(2026, 7, 6), "end_date": date(2026, 11, 27),
                "teaching_days_per_week": 5, "exam_prep_days": 8, "excluded_days": 4,
                "buffer_slots": 4, "notes": "Standard 18-week odd semester."},
    }

    def _seed_batches(self):
        all_uni_ids = [u.pk for u in self.universities.values()]
        self.batches = {
            "B1": batch_ops.create_batch(self.head_actor, program=self.program, data={
                "name": "Batch 1", "intake_year": None, "intake_label": "Initial intake",
                "start_date": date(2023, 7, 1), "total_semesters": 8,
                "current_semester_number": 8, "university_ids": [self.universities["AUR"].pk],
            }),
            "B2": batch_ops.create_batch(self.head_actor, program=self.program, data={
                "name": "Batch 2", "intake_year": 2024, "start_date": date(2024, 7, 1),
                "total_semesters": 8, "current_semester_number": 6,
                "university_ids": [self.universities["AUR"].pk, self.universities["MRU"].pk],
            }),
            "B3": batch_ops.create_batch(self.head_actor, program=self.program, data={
                "name": "Batch 3", "intake_year": 2025, "start_date": date(2025, 7, 1),
                "total_semesters": 8, "current_semester_number": 4,
                "university_ids": all_uni_ids,
            }),
            "B4": batch_ops.create_batch(self.head_actor, program=self.program, data={
                "name": "Batch 4", "intake_year": 2026, "start_date": date(2026, 7, 1),
                "total_semesters": 8, "current_semester_number": 2,
                "university_ids": all_uni_ids,
            }),
        }

    def _seed_batch_curriculum(self):
        batch_ops.set_batch_curriculum(
            self.head_actor, self.batches["B3"], semester_number=4,
            course_ids=[self.courses["DSA201"].pk, self.courses["DB201"].pk, self.courses["WEB301"].pk],
        )
        batch_ops.set_batch_curriculum(
            self.head_actor, self.batches["B3"], semester_number=5,
            course_ids=[self.courses["WEB301"].pk, self.courses["DB201"].pk],
        )
        batch_ops.set_batch_curriculum(
            self.head_actor, self.batches["B4"], semester_number=2,
            course_ids=[self.courses["PY101"].pk, self.courses["DSA201"].pk],
        )
        batch_ops.set_batch_curriculum(
            self.head_actor, self.batches["B4"], semester_number=3,
            course_ids=[self.courses["DSA201"].pk, self.courses["WEB301"].pk],
        )

    def _seed_courses(self):
        self.courses = {}
        self.base_modules = {}
        self.rollout_changes = {}
        for code, title in COURSES:
            course = course_ops.create_course(self.csi_actor, program=self.program, data={
                "code": code, "title": title,
                "description": f"Base NIAT curriculum for {title}.",
                **self.COURSE_LTP.get(code, {}),
            })
            self.base_modules[code] = []
            course_ops.upload_base_version(
                self.head_actor, course, notes="Initial NIAT base curriculum.",
                artifact_file=self._document(course, "Base v1", "NIAT base curriculum", [], []),
            )
            self.courses[code] = course
        for code, cal in self.UNIVERSITY_CALENDARS.items():
            calendar_ops.upsert_term_calendar(
                self.csi_actor, university=self.universities[code], term=self.term, data=cal,
            )
            even_cal = {
                **cal,
                "start_date": date(2027, 1, 11),
                "end_date": date(2027, 5, 21),
                "notes": f"{cal['notes']} (Even semester)",
            }
            calendar_ops.upsert_term_calendar(
                self.platform_actor, university=self.universities[code], term=self.next_term,
                data=even_cal,
            )
            calendar_ops.upsert_term_calendar(
                self.head_actor, university=self.universities[code],
                batch=self.batches["B3"], semester_number=4, data=even_cal,
            )
            calendar_ops.upsert_term_calendar(
                self.head_actor, university=self.universities[code],
                batch=self.batches["B4"], semester_number=2, data=even_cal,
            )
        self.base_modules["WEB301"] = [
            ("Deployment & CI", ["Docker basics", "CI pipelines", "Deploying to the cloud"]),
        ]
        web_v2 = course_ops.upload_base_version(
            self.csi_actor, self.courses["WEB301"], notes="Adds a deployment and CI module.",
            ask_csi_head=True,
            artifact_file=self._document(self.courses["WEB301"], "Base v2",
                                         "NIAT base curriculum",
                                         ["Adds a deployment and CI module."],
                                         self.base_modules["WEB301"]),
        )
        course_ops.review_base_version(self.head_actor, web_v2, action="approve")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def _raise(self, course, universities, *, actor=None, ask_csi_head=False,
               is_tentative=False, start_in_prep=False, initiated_by_side="csi",
               batch_key="B3", semester_number=4):
        return rollout_ops.raise_for_approval(
            actor or self.csi_actor, course=self.courses[course], term=self.term,
            batch=self.batches[batch_key], semester_number=semester_number,
            universities=[self.universities[code] for code in universities],
            ask_csi_head=ask_csi_head, is_tentative=is_tentative,
            start_in_prep=start_in_prep, initiated_by_side=initiated_by_side,
        )

    def _act(self, rollout, actor, action, reason="", **extra):
        rollout.refresh_from_db()
        return rollout_ops.transition_rollout(actor, rollout, action=action, note=reason,
                                              **extra)

    def _sequence(self, rollout, actor, note="", *, slots=42):
        code = f"{rollout.course.code}-{rollout.university.code}".lower()
        return self._act(
            rollout, actor, "submit_prod_sequence", note,
            learning_portal_url=f"https://learning.ccbp.in/course/{code}",
            prod_sequence_url=f"https://docs.google.com/spreadsheets/d/prod-seq-{code}",
            estimated_slots_required=slots,
        )

    def _to_program_ops(self, rollout, actor, note="", *, slots_note="45 slots available"):
        return self._act(rollout, actor, "hand_over_to_program_ops", note,
                         available_slots_note=slots_note)

    def _teachos_live(self, rollout, note=""):
        code = f"{rollout.course.code}-{rollout.university.code}".upper()
        return self._act(rollout, self.program_ops_actor, "mark_loaded_in_teachos", note,
                         teachos_reference=f"TeachOS #{code}-2026")

    def _stage(self, rollout, actor, stage, note=""):
        rollout.refresh_from_db()
        return rollout_ops.update_content_stage(actor, rollout, stage=stage, note=note)

    def _version(self, rollout, notes, actor=None):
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
        return course_ops.upload_rollout_version(actor or self.csi_actor, rollout, notes=notes,
                                                 artifact_file=document)

    def _comment(self, actor, body, *, rollout=None, course=None):
        return post_communication(
            actor, rollout=rollout, course=course, body=body,
            entry_type=CommunicationEntryType.COMMENT, channel=CommunicationChannel.PLATFORM,
        )

    def _edits_due_in(self, rollout, hours):
        """#2: Keep edits_requested_at and edits_due_at mathematically consistent (+2 working days)."""
        target_due = self.now + timedelta(hours=hours)
        # Walk backwards 2 working days from target_due to derive a realistic requested_at.
        requested = target_due
        back = 0
        while back < 2:
            requested -= timedelta(days=1)
            if requested.weekday() < 5:
                back += 1
        actual_due = edits_due_at(requested)
        CourseRollout.objects.filter(pk=rollout.pk).update(
            edits_requested_at=requested,
            edits_due_at=actual_due,
        )

    def _age(self, rollout, days):
        CourseRollout.objects.filter(pk=rollout.pk).update(
            status_changed_at=self.now - timedelta(days=days)
        )

    # ------------------------------------------------------------------ #
    # Rollouts: one scenario per status
    # ------------------------------------------------------------------ #

    def _seed_archived_test_course(self):
        """#5: DSA202 is QA-only (is_test_data=True) and archived; never visible to universities."""
        course = course_ops.create_course(self.csi_actor, program=self.program, data={
            "code": "DSA202",
            "title": "Testing",
            "description": "Internal QA course (gradient-descent fixture); not for universities.",
            "credits": Decimal("5.0"),
            "lecture_classes_per_week": 4,
            "tutorial_classes_per_week": 0,
            "practice_classes_per_week": 2,
            "is_test_data": True,
        })
        course_ops.upload_base_version(
            self.csi_actor, course,
            artifact_file=self._document(
                course, "Base v1", "NIAT base curriculum", [], [],
            ),
            notes="research-Gradient-Descent.docx",
        )
        platform_ops.archive_course(self.platform_actor, course)

    def _seed_rollouts(self):
        aur, mru, svu = (self.university_actors[code] for code in ("AUR", "MRU", "SVU"))
        cdu = self.university_actors["CDU"]

        bos_delivery.create_requirement(
            cdu, self.universities["CDU"],
            category="credit_hours",
            title="6-day teaching week cap",
            body="All LTP must fit Mon–Sat; no Sunday sessions without Dean approval.",
        )

        # CDU self-serve adaptation request (CSI accepts in demos).
        adapt_web_cdu_pending = rollout_ops.request_adaptation(
            cdu,
            course=self.courses["WEB301"],
            term=self.term,
            batch=self.batches["B3"],
            semester_number=4,
            note="Dean wants WEB301 adapted for our 6-day calendar before odd semester.",
        )

        # PY101: Priya raised AUR + MRU for Batch 4 Sem 2 and asked the CSI Head first; both wait (bulk demo).
        py_aur, py_mru = self._raise("PY101", ["AUR", "MRU"], ask_csi_head=True, batch_key="B4", semester_number=2)
        self._comment(self.csi_actor, "Raised PY101 for AUR and MRU with the base curriculum; "
                      "no university-specific changes needed this term.", course=py_aur.course)

        # DSA201 AUR: Priya asked the Head, who asked for changes; Priya is revising.
        dsa_aur, dsa_mru = self._raise("DSA201", ["AUR", "MRU"], ask_csi_head=True)
        self._act(dsa_aur, self.head_actor, "request_changes",
                  "AUR's placement cell wants a competitive programming module. "
                  "Please add it before this goes out.")
        self._version(dsa_aur, "Adds a competitive programming module for AUR.")
        self._comment(self.csi_actor, "Uploaded v1 with the CP module. Checking the lab hours "
                      "with Karthik before resubmitting.", rollout=dsa_aur)
        self._age(dsa_aur, 1)

        # DSA201 MRU: approved by the Head, waiting on MRU's Academic Head.
        self._act(dsa_mru, self.head_actor, "approve_and_send")
        self._age(dsa_mru, 2)

        # WEB301: sent straight to the universities. AUR requested edits (SLA at risk), MRU
        # (breached); Karthik asked the Head to approve SVU's revision.
        web_aur, web_mru = self._raise("WEB301", ["AUR", "MRU"])
        web_svu = self._raise("WEB301", ["SVU"], actor=self.csi2_actor)[0]
        self._comment(self.aur_member, "Our students haven't done Docker before. Can the "
                      "deployment module start with a containers primer?", rollout=web_aur)
        self._act(web_aur, aur, "request_edits", edits=[
            "Add a one-week containers primer before the Deployment & CI module.",
            "Move the testing unit before deployment, with 6 hours of labs.",
            "Give each unit an hour estimate so we can map it to our timetable.",
        ])
        rollout_ops.mark_requested_edit(self.csi_actor, web_aur.requested_edits.first(),
                                        done=True)
        rollout_ops.add_requested_edits(aur, web_aur, edits=[
            "Add a mini project at the end of the React unit."])
        self._edits_due_in(web_aur, 5)
        self._comment(self.csi_actor, "Working on the primer with the content team; revised "
                      "document coming tomorrow.", rollout=web_aur)
        self._act(web_mru, mru, "request_edits",
                  "Replace the AWS deployment lab with Azure; MRU has Azure credits only.")
        self._edits_due_in(web_mru, -20)
        self._act(web_svu, svu, "request_edits", "Split the React module into two weeks.")
        self._version(web_svu, "Splits the React module into two weeks for SVU.",
                      actor=self.csi2_actor)
        self._act(web_svu, self.csi2_actor, "submit_to_csi_head")
        self._comment(self.csi2_actor, "React split is done, Anitha. Can you sign off before "
                      "it goes back to SVU?", rollout=web_svu)

        # DB201: AUR approved and with the content team (loading on learning.ccbp); CDU approved,
        # ready to hand over; MRU in pre-send prep (SME alignment before v1 goes out, tentative).
        db_aur = self._raise("DB201", ["AUR"], initiated_by_side="university")[0]
        db_cdu = self._raise("DB201", ["CDU"], actor=self.csi2_actor)[0]
        db_mru = self._raise("DB201", ["MRU"], start_in_prep=True, is_tentative=True,
                             initiated_by_side="program_ops")[0]
        self._comment(self.csi_actor, "Aligning with SMEs on MRU's NoSQL requirement before "
                      "sharing v1.", rollout=db_mru)
        self._act(db_aur, aur, "approve", "Looks good. Approved for the odd semester.")
        self._act(db_cdu, cdu, "approve", "Approved after the Dean's review call.")
        self._act(db_aur, self.csi_actor, "hand_over_to_content",
                  "Approved syllabus handed over for learning.ccbp + Prod Sequence.",
                  content_team=self.python_team)
        self._stage(db_aur, self.content_actor, ContentStage.PORTAL_LOADING,
                    "Slides and lab notebooks are done; loading on learning.ccbp by Friday.")

        # DSA201 CDU: Prod Sequence submitted to CSI for slot review after one round of trimming.
        dsa_cdu = self._raise("DSA201", ["CDU"], actor=self.csi2_actor)[0]
        self._act(dsa_cdu, cdu, "approve")
        self._act(dsa_cdu, self.csi2_actor, "hand_over_to_content", content_team=self.web_team)
        self._sequence(dsa_cdu, self.content2_actor, "Initial sequence ready.", slots=56)
        self._act(dsa_cdu, self.csi2_actor, "request_content_fixes",
                  "CDU has only 46 slots this semester; please trim practice sets to fit.")
        self._sequence(dsa_cdu, self.content2_actor,
                       "Trimmed optional practice sets to 44 slots.", slots=44)

        # PY101 CDU: university-requested adaptation accepted by CSI, then through delivery.
        py_cdu = rollout_ops.request_adaptation(
            cdu, course=self.courses["PY101"], term=self.term,
            note="Academic council approved Python for odd semester 2026.",
        )
        self._act(py_cdu, self.csi2_actor, "accept_adaptation_request")
        self._act(py_cdu, self.csi2_actor, "send_to_university")
        self._act(py_cdu, cdu, "approve")
        self._act(py_cdu, self.csi2_actor, "hand_over_to_content",
                  content_team=self.python_team)
        self._sequence(py_cdu, self.content_actor, "All topics loaded on learning.ccbp.", slots=40)
        self._to_program_ops(py_cdu, self.csi2_actor,
                             "Fits CDU's 45-slot calendar with 5 buffer slots.",
                             slots_note="45 available + 5 buffer")

        # WEB301 CDU: university-requested adaptation still awaiting CSI accept (see adapt_web_cdu_pending).

        # PY101 SVU: live after one edit round returned within SLA and TeachOS load.
        py_svu = self._raise("PY101", ["SVU"], actor=self.csi2_actor)[0]
        self._act(py_svu, svu, "request_edits", "Add a mini project on file handling.")
        self._version(py_svu, "Adds a file-handling mini project for SVU.",
                      actor=self.csi2_actor)
        self._act(py_svu, self.csi2_actor, "send_to_university")
        self._act(py_svu, svu, "approve")
        self._act(py_svu, self.csi2_actor, "hand_over_to_content",
                  content_team=self.python_team)
        self._sequence(py_svu, self.content_actor, slots=38)
        self._to_program_ops(py_svu, self.csi2_actor, slots_note="42 available")
        py_svu = self._teachos_live(py_svu, "Loaded in TeachOS and instructors aligned.")
        self._age(py_svu, 10)
        bos_delivery.log_delivery_feedback(
            self.instructor_actor,
            py_svu,
            channel="in_app",
            body="Week 2 lab sheet missing on TeachOS — instructors using PDF workaround.",
            zoho_ticket_url="https://desk.zoho.in/support/nxtwave/ShowHomePage.do#Cases/dv/12345",
        )

        # DSA201 SVU: live, but its edit round came back after the SLA.
        dsa_svu = self._raise("DSA201", ["SVU"], actor=self.csi2_actor)[0]
        self._act(dsa_svu, svu, "request_edits", "Add graph algorithms practice sets.")
        self._edits_due_in(dsa_svu, -30)
        self._version(dsa_svu, "Adds graph algorithm practice sets for SVU.",
                      actor=self.csi2_actor)
        self._act(dsa_svu, self.csi2_actor, "send_to_university")
        self._act(dsa_svu, svu, "approve")
        self._act(dsa_svu, self.csi2_actor, "hand_over_to_content", content_team=self.web_team)
        self._sequence(dsa_svu, self.content2_actor, slots=44)
        self._to_program_ops(dsa_svu, self.csi2_actor, slots_note="46 available")
        self._teachos_live(dsa_svu)
        self._age(dsa_svu, 6)

        post_communication(
            self.csi_actor, rollout=web_mru,
            body="Called MRU's academic coordinator: Azure lab swap confirmed, content team "
                 "is rebuilding the lab.",
            entry_type=CommunicationEntryType.INTERACTION_LOG, channel=CommunicationChannel.CALL,
            occurred_at=self.now - timedelta(hours=6), participants_text="Academic Coordinator",
        )

    def _seed_head_reviews(self):
        """Coordinator changes waiting for the CSI Head: a new base version and a course edit."""
        py101 = self.courses["PY101"]
        modules = [("Testing with pytest", ["Unit tests", "Fixtures", "Mocking"])]
        course_ops.upload_base_version(
            self.csi_actor, py101, notes="Adds a testing module with pytest.", ask_csi_head=True,
            artifact_file=self._document(py101, "Base v2", "NIAT base curriculum",
                                         ["Adds a testing module with pytest."], modules),
        )
        course_ops.update_course(self.csi2_actor, self.courses["DB201"], {
            "title": "Database Management Systems & SQL",
            "description": "Base NIAT curriculum for relational databases, SQL and indexing.",
        }, ask_csi_head=True)
