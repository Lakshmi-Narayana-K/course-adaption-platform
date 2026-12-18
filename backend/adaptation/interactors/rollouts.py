from datetime import date

from django.db import transaction
from django.utils import timezone

from adaptation.constants.enums import (
    AuditEntityType,
    ContentStage,
    InitiatedBySide,
    RolloutStatus,
    SlotFeasibilityStatus,
)
from adaptation.domain.slots import compute_slot_feasibility
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit, snapshot
from adaptation.domain.state_machine import rollout_state_machine
from adaptation.exceptions import DomainError
from adaptation.interactors.common import edit_sla_snapshot, edits_due_at, holidays, seconds_since
from adaptation.interactors.communications import post_communication
from adaptation.interactors.courses import approved_base_versions
from adaptation.models import (
    AuditLog,
    Batch,
    ContentTeam,
    Course,
    CourseRollout,
    RequestedEdit,
    Term,
    University,
    UniversityTermCalendar,
)

APPROVAL_FIELDS = ("approved_by", "approved_at", "approval_note", "approval_on_behalf_of")

# A reason given with these actions is also posted to the rollout's timeline.
REASON_PREFIXES = {
    "request_changes": "CSI Head requested changes: ",
    "request_edits": "Requested edits: ",
    "request_content_fixes": "Sent back to the content team: ",
    "return_to_csi": "Program Ops returned to CSI: ",
}
# A university request round stays open until the status it waits for comes back.
REQUEST_ROUND_CLOSED_BY = {
    "request_edits": RolloutStatus.AWAITING_UNIVERSITY_REVIEW,
}
RESEND_PREFIX = "Resending the same document: "


def _validated_prod_sequence_url(url: str) -> str:
    link = (url or "").strip()
    if not link:
        raise DomainError("Add the Prod Sequence sheet link for CSI to review.",
                          code="prod_sequence_url_required")
    lowered = link.lower()
    if "docs.google.com/spreadsheets" not in lowered:
        raise DomainError(
            "The Prod Sequence link must be a Google Sheets URL "
            "(https://docs.google.com/spreadsheets/…).",
            code="invalid_prod_sequence_url",
        )
    return link


def _slot_feasibility(rollout: CourseRollout):
    calendar = None
    if rollout.batch_id and rollout.semester_number:
        calendar = UniversityTermCalendar.objects.filter(
            university_id=rollout.university_id,
            batch_id=rollout.batch_id,
            semester_number=rollout.semester_number,
        ).first()
    if calendar is None and rollout.term_id:
        calendar = UniversityTermCalendar.objects.filter(
            university_id=rollout.university_id,
            term_id=rollout.term_id,
            batch__isnull=True,
        ).first()
    return compute_slot_feasibility(
        calendar=calendar,
        course=rollout.course,
        rollout=rollout,
        holidays=holidays(),
    )


def _ensure_resend_rules(rollout: CourseRollout, action: str, *, resend_same_version: bool,
                          note: str) -> None:
    if action not in ("send_to_university", "submit_to_csi_head"):
        return
    if rollout.status != RolloutStatus.EDITS_REQUESTED_BY_UNIVERSITY:
        return
    log = _latest_request_log(rollout)
    if log is None or log.event_type != "status_changed:request_edits":
        return
    if rollout.audit_logs.filter(
        event_type="version_uploaded", created_at__gte=log.created_at,
    ).exists():
        return
    if not resend_same_version:
        raise DomainError(
            "Upload a revised document after the university's edit request, or confirm you are "
            "sending the same document again.",
            code="resend_requires_confirmation",
        )
    if not (note or "").strip():
        raise DomainError(
            "Say why you are sending the same document again.",
            code="reason_required",
        )


@transaction.atomic
def raise_for_approval(
    actor: Actor,
    *,
    course: Course,
    term: Term | None = None,
    batch: Batch | None = None,
    semester_number: int | None = None,
    universities: list[University],
    coordinator=None,
    ask_csi_head: bool = False,
    is_tentative: bool = False,
    initiated_by_side: str = InitiatedBySide.CSI,
    start_in_prep: bool = False,
) -> list[CourseRollout]:
    """Create one rollout per university from the course's latest approved base version.

    Supports both batch + semester_number (#34, #35) and legacy term scoping.
    """
    policy.require(actor, Permission.MANAGE_COURSES)
    if course.is_test_data:
        raise DomainError(
            "Courses marked as test data can never be sent to a university.",
            code="test_course_blocked",
        )
    if batch is None and term is None:
        raise DomainError("Select a batch and semester.", code="scope_required")
    if batch is not None:
        if not semester_number or semester_number < 1 or semester_number > batch.total_semesters:
            raise DomainError("Select a valid semester number for this batch.",
                              code="invalid_semester")
        if batch.program_id != course.program_id:
            raise DomainError("The batch belongs to a different program than the course.")
    elif term is not None and term.program_id != course.program_id:
        raise DomainError("The semester belongs to a different program than the course.")
    base_version = approved_base_versions(course).first()
    if base_version is None:
        raise DomainError("The course needs an approved base version before it can be shared.",
                          code="no_approved_base")
    if not universities:
        raise DomainError("Select at least one university.")

    now = timezone.now()
    if start_in_prep:
        sends_directly = False
        status = RolloutStatus.PREPARING_FOR_UNIVERSITY
        event_type = "rollout_prepared"
    else:
        sends_directly = actor.can(Permission.APPROVE_OUTGOING) or not ask_csi_head
        status = (RolloutStatus.AWAITING_UNIVERSITY_REVIEW if sends_directly
                  else RolloutStatus.AWAITING_CSI_HEAD)
        event_type = "sent_to_university" if sends_directly else "raised_for_approval"
    created: list[CourseRollout] = []
    for university in universities:
        if university.program_id != course.program_id:
            raise DomainError(f"{university.code} belongs to a different program.")
        if batch is not None:
            if CourseRollout.objects.filter(
                university=university, batch=batch, semester_number=semester_number, course=course,
                archived_at__isnull=True,
            ).exists():
                raise DomainError(
                    f"{course.code} is already raised for {university.code} in "
                    f"{batch.name} · Sem {semester_number}."
                )
        elif CourseRollout.objects.filter(
            university=university, course=course, term=term, batch__isnull=True,
            archived_at__isnull=True,
        ).exists():
            raise DomainError(
                f"{course.code} is already raised for {university.code} in {term.code}."
            )
        rollout = CourseRollout.objects.create(
            university=university, course=course, term=term,
            batch=batch, semester_number=semester_number,
            coordinator=coordinator or university.default_coordinator or actor.user,
            base_version=base_version, current_version=base_version,
            released_version=base_version if sends_directly else None,
            status=status, status_changed_at=now,
            is_tentative=is_tentative, initiated_by_side=initiated_by_side,
            raised_by=actor.user, raised_at=now,
            sent_to_university_at=now if sends_directly else None,
        )
        scope_label = (
            batch.semester_label(semester_number) if batch is not None and semester_number
            else (term.code if term else "")
        )
        record_audit(
            entity_type=AuditEntityType.ROLLOUT,
            actor_user=actor.user,
            event_type=event_type,
            rollout=rollout,
            to_status=status,
            after={"version": base_version.label, "term": scope_label,
                   **({"batch": batch.display_name, "semester_number": semester_number}
                      if batch is not None else {}),
                   **({"tentative": True} if is_tentative else {})},
        )
        created.append(rollout)
    return created


@transaction.atomic
def request_adaptation(
    actor: Actor,
    *,
    course: Course,
    term: Term | None = None,
    batch: Batch | None = None,
    semester_number: int | None = None,
    note: str = "",
    is_tentative: bool = False,
) -> CourseRollout:
    """University requests a course adaptation for their own university (CSI accepts later)."""
    policy.require(actor, Permission.REQUEST_ADAPTATION)
    if course.is_test_data:
        raise DomainError(
            "Test courses are not available for adaptation.",
            code="test_course_blocked",
        )
    if batch is None and term is None:
        raise DomainError("Select a batch and semester.", code="scope_required")
    if batch is not None:
        if not semester_number or semester_number < 1 or semester_number > batch.total_semesters:
            raise DomainError("Select a valid semester number for this batch.",
                              code="invalid_semester")
        if batch.program_id != course.program_id:
            raise DomainError("The batch belongs to a different program than the course.")
    elif term is not None and term.program_id != course.program_id:
        raise DomainError("The semester belongs to a different program than the course.")
    if not actor.is_university_scoped:
        raise DomainError("Only university users can request adaptation from this endpoint.")
    from django.contrib.auth import get_user_model

    from adaptation.constants.enums import Role

    User = get_user_model()
    university = University.objects.select_related("default_coordinator").get(
        pk=actor.university_id,
    )
    coordinator = university.default_coordinator
    if coordinator is None:
        coordinator = (
            User.objects.filter(
                is_active=True,
                profile__role=Role.CSI_ADMIN,
                profile__program_id=university.program_id,
            )
            .order_by("username")
            .first()
        )
    if coordinator is None:
        coordinator = (
            User.objects.filter(
                is_active=True,
                profile__role=Role.CSI_MEMBER,
                profile__program_id=university.program_id,
            )
            .order_by("username")
            .first()
        )
    if coordinator is None:
        raise DomainError(
            "No CSI coordinator is available for your program. Ask CSI to set a default "
            "coordinator in Contacts.",
            code="no_default_coordinator",
        )
    base_version = approved_base_versions(course).first()
    if base_version is None:
        raise DomainError("This course is not available for adaptation yet.",
                          code="no_approved_base")
    if batch is not None:
        if CourseRollout.objects.filter(
            university=university, batch=batch, semester_number=semester_number, course=course,
            archived_at__isnull=True,
        ).exists():
            raise DomainError(
                f"{course.code} is already raised or requested for "
                f"{batch.name} · Sem {semester_number}.",
            )
    elif CourseRollout.objects.filter(
        university=university, course=course, term=term, batch__isnull=True,
        archived_at__isnull=True,
    ).exists():
        raise DomainError(
            f"{course.code} is already raised or requested for {term.code}.",
        )
    now = timezone.now()
    rollout = CourseRollout.objects.create(
        university=university, course=course, term=term,
        batch=batch, semester_number=semester_number,
        coordinator=coordinator,
        base_version=base_version, current_version=base_version,
        status=RolloutStatus.ADAPTATION_REQUESTED, status_changed_at=now,
        is_tentative=is_tentative, initiated_by_side=InitiatedBySide.UNIVERSITY,
        adaptation_request_note=note.strip(),
        raised_by=actor.user, raised_at=now,
    )
    scope_label = (
        batch.semester_label(semester_number) if batch is not None and semester_number
        else (term.code if term else "")
    )
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="adaptation_requested",
        rollout=rollout,
        to_status=RolloutStatus.ADAPTATION_REQUESTED,
        after={"course": course.code, "term": scope_label, "note": note.strip()},
    )
    return rollout


@transaction.atomic
def decline_adaptation_request(actor: Actor, rollout: CourseRollout, *, reason: str = "") -> None:
    policy.require(actor, Permission.MANAGE_COURSES)
    policy.ensure_university_access(actor, rollout.university_id)
    if rollout.status != RolloutStatus.ADAPTATION_REQUESTED:
        raise DomainError("Only pending adaptation requests can be declined.")
    reason = (reason or "").strip()
    if not reason:
        raise DomainError("Say why the adaptation request is being declined.",
                          code="reason_required")
    rollout.adaptation_decline_reason = reason
    rollout.save(update_fields=["adaptation_decline_reason", "updated_at"])
    _move(
        rollout,
        to_status=RolloutStatus.ADAPTATION_DECLINED,
        actor_user=actor.user,
        event_type="adaptation_declined",
        extra_after={"reason": reason},
    )
    post_communication(
        actor, rollout=rollout,
        body=f"CSI declined the adaptation request: {reason}",
        reason_for="adaptation_declined",
    )


def _move(rollout: CourseRollout, *, to_status: str, actor_user, event_type: str,
          on_behalf_of: str = "", extra_after: dict | None = None) -> CourseRollout:
    from_status = rollout.status
    duration = seconds_since(rollout.status_changed_at)
    before = snapshot(rollout, ["status", *APPROVAL_FIELDS])
    rollout.status = to_status
    rollout.status_changed_at = timezone.now()
    rollout.save()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor_user,
        event_type=event_type,
        rollout=rollout,
        on_behalf_of=on_behalf_of,
        from_status=from_status,
        to_status=to_status,
        before=before,
        after={**snapshot(rollout, ["status", *APPROVAL_FIELDS]), **(extra_after or {})},
        duration_in_previous_status_sec=duration,
    )
    return rollout


def _release_to_university(rollout: CourseRollout, now) -> dict:
    """Bookkeeping when a version reaches the university; returns extra audit data."""
    extra = {"released_version": rollout.current_version.label}
    rollout.released_version = rollout.current_version
    rollout.sent_to_university_at = now
    snapshot_ = edit_sla_snapshot(rollout)
    if snapshot_ is not None:
        extra["edit_sla_met"] = snapshot_.remaining_seconds >= 0
        rollout.edits_requested_at = None
        rollout.edits_due_at = None
    return extra


@transaction.atomic
def transition_rollout(
    actor: Actor,
    rollout: CourseRollout,
    *,
    action: str,
    note: str = "",
    on_behalf_of: str = "",
    content_team: ContentTeam | None = None,
    approval_reference_url: str = "",
    bos_meeting_date: date | None = None,
    bos_resolution_reference: str = "",
    bos_minutes_url: str = "",
    learning_portal_url: str = "",
    prod_sequence_url: str = "",
    estimated_slots_required: int | None = None,
    available_slots_note: str = "",
    teachos_reference: str = "",
    edits: list[str] | None = None,
    resend_same_version: bool = False,
) -> CourseRollout:
    """Move a rollout along the workflow.

    Handing over to content needs ``content_team``. Submitting a Prod Sequence needs a
    ``prod_sequence_url`` (reusing any link already saved) and optionally records
    ``estimated_slots_required``. Requesting edits takes ``edits`` (any number of points),
    tracked one by one.
    """
    rollout = CourseRollout.objects.select_for_update().select_related(
        "course", "current_version",
    ).get(pk=rollout.pk)
    if rollout.status == RolloutStatus.COMPLETED:
        raise DomainError("Completed rollouts are read-only.", code="rollout_completed")
    if bos_meeting_date is not None and bos_meeting_date > timezone.localdate():
        raise DomainError("BoS meeting date must be today or earlier.", code="future_bos_date")
    policy.ensure_university_access(actor, rollout.university_id)
    policy.ensure_on_behalf_of_allowed(actor, on_behalf_of)
    _ensure_resend_rules(rollout, action, resend_same_version=resend_same_version, note=note)
    edit_points = _clean_edits(edits)
    if action in REQUEST_ROUND_CLOSED_BY:
        edit_points = edit_points or _clean_edits([note])
        note = _numbered(edit_points)
    transition = rollout_state_machine.validate(
        entity=rollout, action=action, role=actor.role, reason=note
    )
    now = timezone.now()
    to_status = transition.to_state
    extra = {"note": note} if note else {}
    if to_status == RolloutStatus.AWAITING_UNIVERSITY_REVIEW:
        extra.update(_release_to_university(rollout, now))
    if action in REASON_PREFIXES:
        reviewed = (rollout.released_version if action == "request_edits"
                    else rollout.current_version)
        extra["version"] = f"Base {reviewed.label}" if reviewed.is_base else reviewed.label
    if action == "request_edits":
        rollout.edits_requested_at = now
        rollout.edits_due_at = edits_due_at(now)
    if action == "approve":
        rollout.approved_by = actor.user
        rollout.approved_at = now
        rollout.approval_note = note
        rollout.approval_on_behalf_of = on_behalf_of
        if approval_reference_url:
            rollout.approval_reference_url = approval_reference_url
            extra["approval_reference_url"] = approval_reference_url
        if bos_meeting_date:
            rollout.bos_meeting_date = bos_meeting_date
            extra["bos_meeting_date"] = bos_meeting_date.isoformat()
        if bos_resolution_reference:
            rollout.bos_resolution_reference = bos_resolution_reference
            extra["bos_resolution_reference"] = bos_resolution_reference
        if bos_minutes_url:
            rollout.bos_minutes_url = bos_minutes_url
            extra["bos_minutes_url"] = bos_minutes_url
    if action == "hand_over_to_content":
        if content_team is None:
            raise DomainError("Choose the content team to hand over to.",
                              code="content_team_required")
        rollout.content_team = content_team
        rollout.content_stage = ContentStage.COURSE_CREATION
        rollout.handed_to_content_at = now
        extra["content_team"] = content_team.name
    if action == "submit_prod_sequence":
        link = _validated_prod_sequence_url(prod_sequence_url or rollout.prod_sequence_url or "")
        rollout.content_stage = ContentStage.PROD_SEQUENCE_PREP
        extra["content_stage"] = rollout.content_stage
        rollout.prod_sequence_url = link
        rollout.prod_sequence_submitted_at = now
        extra["prod_sequence_url"] = link
        if learning_portal_url:
            rollout.learning_portal_url = learning_portal_url
            extra["learning_portal_url"] = learning_portal_url
        if estimated_slots_required is not None:
            rollout.estimated_slots_required = estimated_slots_required
            extra["estimated_slots_required"] = estimated_slots_required
    if action == "request_content_fixes":
        rollout.content_stage = ContentStage.FIXING_ISSUES
    if action == "hand_over_to_program_ops":
        if rollout.estimated_slots_required is None:
            raise DomainError(
                "Add an estimated slot count on the Prod Sequence before handing over to "
                "Program Ops.",
                code="slot_estimate_required",
            )
        feasibility = _slot_feasibility(rollout)
        if feasibility.status == SlotFeasibilityStatus.OVERFLOW:
            overflow_reason = (note or "").strip()
            if not overflow_reason:
                raise DomainError(
                    "The Prod Sequence exceeds available slots. Add a reason in the note field "
                    "so Program Ops knows why you are handing over anyway.",
                    code="overflow_reason_required",
                )
            rollout.slot_overflow_override_reason = overflow_reason
            extra["slot_overflow_override_reason"] = overflow_reason
        rollout.handed_to_program_ops_at = now
        if available_slots_note:
            rollout.available_slots_note = available_slots_note
            extra["available_slots_note"] = available_slots_note
    if action == "mark_loaded_in_teachos":
        reference = (teachos_reference or "").strip()
        if not reference:
            raise DomainError(
                "Add the TeachOS / Campus Admin reference before marking Live.",
                code="teachos_reference_required",
            )
        if rollout.deviations.filter(bos_reason="").exists():
            raise DomainError(
                "Each deviation in the register needs a BoS reason before the course goes Live.",
                code="deviation_bos_required",
            )
        rollout.teachos_loaded_at = now
        rollout.live_at = now
        rollout.teachos_reference = reference
        extra["teachos_reference"] = reference
    rollout = _move(rollout, to_status=to_status, actor_user=actor.user,
                    event_type=f"status_changed:{action}", on_behalf_of=on_behalf_of,
                    extra_after=extra)
    if action in REQUEST_ROUND_CLOSED_BY:
        _create_edits(rollout, _latest_request_log(rollout), edit_points, actor.user)
    if action in ("send_to_university", "submit_to_csi_head") and resend_same_version and (note or "").strip():
        post_communication(
            actor, rollout=rollout,
            body=f"{RESEND_PREFIX}{note.strip()}",
            on_behalf_of=on_behalf_of, reason_for=action,
        )
    elif action in REASON_PREFIXES:
        post_communication(actor, rollout=rollout, body=f"{REASON_PREFIXES[action]}{note}",
                           on_behalf_of=on_behalf_of, reason_for=action)
    return rollout


def _clean_edits(edits: list[str] | None) -> list[str]:
    return [edit.strip() for edit in (edits or []) if edit and edit.strip()]


def _numbered(edits: list[str]) -> str:
    if len(edits) == 1:
        return edits[0]
    return "\n".join(f"{number}. {edit}" for number, edit in enumerate(edits, 1))


def _latest_request_log(rollout: CourseRollout) -> AuditLog | None:
    return (rollout.audit_logs.filter(event_type__in=[
        f"status_changed:{action}" for action in REQUEST_ROUND_CLOSED_BY])
            .order_by("-created_at").first())


def _open_request_log(rollout: CourseRollout) -> AuditLog | None:
    """The university's request round still waiting for a revision or a new beta, if any."""
    log = _latest_request_log(rollout)
    if log is None or rollout.audit_logs.filter(
            created_at__gt=log.created_at,
            to_status=REQUEST_ROUND_CLOSED_BY[log.event_type.split(":", 1)[1]]).exists():
        return None
    return log


def _create_edits(rollout: CourseRollout, log: AuditLog, edits: list[str], user,
                  *, added_later: bool = False) -> None:
    RequestedEdit.objects.bulk_create([
        RequestedEdit(rollout=rollout, request_log=log, description=edit, added_by=user,
                      added_later=added_later)
        for edit in edits
    ])


@transaction.atomic
def add_requested_edits(actor: Actor, rollout: CourseRollout, *,
                        edits: list[str]) -> CourseRollout:
    """The university adds points to its open request while CSI is still working on it."""
    policy.require(actor, Permission.REVIEW_ROLLOUT)
    policy.ensure_university_access(actor, rollout.university_id)
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    log = _open_request_log(rollout)
    if log is None:
        raise DomainError("There is no open edit request to add to.", code="no_open_request")
    points = _clean_edits(edits)
    if not points:
        raise DomainError("Add at least one edit.", code="edits_required")
    _create_edits(rollout, log, points, actor.user, added_later=True)
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="edits_added",
        rollout=rollout,
        after={"edits": points, "note": _numbered(points)},
    )
    return rollout


@transaction.atomic
def mark_requested_edit(
    actor: Actor,
    edit: RequestedEdit,
    *,
    done: bool,
    addressed_in_version_id=None,
) -> RequestedEdit:
    """CSI ticks off a requested edit; the university sees it with the revision or new beta."""
    from adaptation.models import CourseVersion

    policy.require(actor, Permission.MANAGE_COURSES)
    rollout = CourseRollout.objects.select_for_update().get(pk=edit.rollout_id)
    if _open_request_log(rollout) != edit.request_log:
        raise DomainError("This request was already answered with a revision.",
                          code="request_closed")
    version = None
    if done and addressed_in_version_id is not None:
        version = CourseVersion.objects.filter(
            pk=addressed_in_version_id, course_id=rollout.course_id,
        ).first()
        if version is None:
            raise DomainError("That version does not belong to this course.", code="invalid_version")
    edit.done_at = timezone.now() if done else None
    edit.done_by = actor.user if done else None
    edit.addressed_in_version = version if done else None
    edit.save(update_fields=["done_at", "done_by", "addressed_in_version", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="requested_edit_marked",
        rollout=rollout,
        after={
            "edit": edit.description[:200],
            "done": done,
            "addressed_in_version": str(version.pk) if version else None,
        },
    )
    return edit


@transaction.atomic
def update_content_stage(actor: Actor, rollout: CourseRollout, *, stage: str,
                         note: str = "") -> CourseRollout:
    """The content team says what they are working on; CSI and the Head follow along."""
    policy.require(actor, Permission.PREPARE_CONTENT)
    rollout = CourseRollout.objects.select_for_update().get(pk=rollout.pk)
    if rollout.status != RolloutStatus.WITH_CONTENT_TEAM:
        raise DomainError("The stage can be updated only while the rollout is with the content "
                          "team.", code="not_with_content_team")
    if stage == ContentStage.FIXING_ISSUES and rollout.content_stage != ContentStage.FIXING_ISSUES:
        raise DomainError("Fixing issues starts only when CSI sends the rollout back from "
                          "testing.", code="fixing_issues_set_by_csi")
    before = snapshot(rollout, ["content_stage"])
    rollout.content_stage = stage
    rollout.save(update_fields=["content_stage", "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="content_stage_updated",
        rollout=rollout,
        before=before,
        after={"content_stage": stage, "stage": rollout.get_content_stage_display(),
               **({"note": note} if note else {})},
    )
    return rollout


@transaction.atomic
def bulk_transition(actor: Actor, rollouts: list[CourseRollout], *, action: str,
                    note: str = "") -> list[CourseRollout]:
    """The CSI Head approving or returning a whole course's rollouts in one go."""
    if not rollouts:
        raise DomainError("Select at least one rollout.")
    return [transition_rollout(actor, rollout, action=action, note=note) for rollout in rollouts]


CSI_UPDATABLE_ROLLOUT_FIELDS = (
    "coordinator", "is_tentative", "approval_reference_url", "learning_portal_url",
    "prod_sequence_url", "estimated_slots_required", "lecture_classes_per_week",
    "tutorial_classes_per_week", "practice_classes_per_week", "available_slots_note",
    "teachos_reference",
)
CONTENT_UPDATABLE_ROLLOUT_FIELDS = (
    "learning_portal_url", "prod_sequence_url", "estimated_slots_required",
)
CSI_SLOT_PLANNING_FIELDS = (
    "estimated_slots_required",
    "lecture_classes_per_week",
    "tutorial_classes_per_week",
    "practice_classes_per_week",
    "available_slots_note",
)
CONTENT_SLOT_PLANNING_FIELDS = ("estimated_slots_required",)


@transaction.atomic
def update_rollout(actor: Actor, rollout: CourseRollout, data: dict) -> CourseRollout:
    if actor.can(Permission.MANAGE_ROLLOUTS):
        allowed = CSI_UPDATABLE_ROLLOUT_FIELDS
    elif (actor.can(Permission.PREPARE_CONTENT)
          and rollout.status == RolloutStatus.WITH_CONTENT_TEAM):
        allowed = CONTENT_UPDATABLE_ROLLOUT_FIELDS
    else:
        policy.require(actor, Permission.MANAGE_ROLLOUTS)
        allowed = CSI_UPDATABLE_ROLLOUT_FIELDS
    changes = {key: value for key, value in data.items() if key in allowed}
    if not changes:
        return rollout
    fields = list(changes.keys())
    before = snapshot(rollout, fields)
    for field, value in changes.items():
        setattr(rollout, field, value)
    rollout.save()
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="rollout_updated",
        rollout=rollout,
        before=before,
        after=snapshot(rollout, fields),
    )
    return rollout


@transaction.atomic
def update_slot_planning(actor: Actor, rollout: CourseRollout, data: dict) -> CourseRollout:
    """Update slot estimates and per-rollout extra buffer classes for slot feasibility checks."""
    from adaptation.constants.enums import Role

    if actor.role == Role.CSI_MEMBER and rollout.coordinator_id != actor.user.id:
        raise DomainError(
            "Only the rollout coordinator or CSI Head can adjust slot planning.",
            code="not_rollout_owner",
        )
    if actor.can(Permission.MANAGE_ROLLOUTS):
        allowed = CSI_SLOT_PLANNING_FIELDS
    elif (actor.can(Permission.PREPARE_CONTENT)
          and rollout.status == RolloutStatus.WITH_CONTENT_TEAM):
        allowed = CONTENT_SLOT_PLANNING_FIELDS
    else:
        policy.require(actor, Permission.MANAGE_ROLLOUTS)
        allowed = CSI_SLOT_PLANNING_FIELDS
    changes = {key: value for key, value in data.items() if key in allowed}
    if not changes:
        return rollout
    fields = list(changes.keys())
    before = snapshot(rollout, fields)
    for field, value in changes.items():
        setattr(rollout, field, value)
    rollout.save(update_fields=[*fields, "updated_at"])
    record_audit(
        entity_type=AuditEntityType.ROLLOUT,
        actor_user=actor.user,
        event_type="slot_planning_updated",
        rollout=rollout,
        before=before,
        after=snapshot(rollout, fields),
    )
    return rollout
