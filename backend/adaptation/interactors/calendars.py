from django.db import transaction

from adaptation.constants.enums import AuditEntityType
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import Batch, Term, University, UniversityTermCalendar

CALENDAR_FIELDS = (
    "start_date",
    "end_date",
    "teaching_days_per_week",
    "exam_prep_days",
    "excluded_days",
    "buffer_slots",
    "notes",
)


@transaction.atomic
def upsert_term_calendar(
    actor: Actor,
    *,
    university: University,
    term: Term | None = None,
    batch: Batch | None = None,
    semester_number: int | None = None,
    data: dict,
) -> UniversityTermCalendar:
    """Create or update a university's semester teaching calendar (CSI or Platform Admin)."""
    policy.require(actor, Permission.MANAGE_CALENDARS)
    if batch is None and term is None:
        raise DomainError("Select a batch and semester (or legacy term).", code="scope_required")
    if batch is not None and not semester_number:
        raise DomainError("Select a semester number for the batch.", code="semester_required")
    start_date = data["start_date"]
    end_date = data["end_date"]
    if end_date < start_date:
        raise DomainError("End date must be on or after the start date.", code="invalid_dates")
    days_per_week = data.get("teaching_days_per_week", 5)
    if days_per_week < 1 or days_per_week > 6:
        raise DomainError("Teaching days per week must be between 1 and 6.", code="invalid_days")

    lookup = (
        {"university": university, "batch": batch, "semester_number": semester_number}
        if batch is not None
        else {"university": university, "term": term, "batch__isnull": True}
    )
    existing = UniversityTermCalendar.objects.filter(**lookup).first()
    before = (
        {
            "start_date": existing.start_date.isoformat(),
            "end_date": existing.end_date.isoformat(),
            "teaching_days_per_week": existing.teaching_days_per_week,
            "exam_prep_days": existing.exam_prep_days,
            "excluded_days": existing.excluded_days,
            "buffer_slots": existing.buffer_slots,
        }
        if existing
        else {}
    )
    defaults = {field: data[field] for field in CALENDAR_FIELDS if field in data}
    defaults["updated_by"] = actor.user
    if batch is not None:
        defaults["term"] = term
        calendar, created = UniversityTermCalendar.objects.update_or_create(
            university=university, batch=batch, semester_number=semester_number, defaults=defaults,
        )
    else:
        calendar, created = UniversityTermCalendar.objects.update_or_create(
            university=university, term=term, batch=None, defaults=defaults,
        )
    record_audit(
        entity_type=AuditEntityType.TERM_CALENDAR,
        actor_user=actor.user,
        event_type="term_calendar_created" if created else "term_calendar_updated",
        before=before,
        after={
            "university_code": university.code,
            "term_code": term.code if term else "",
            "batch": batch.display_name if batch else "",
            "semester_number": semester_number,
            "start_date": calendar.start_date.isoformat(),
            "end_date": calendar.end_date.isoformat(),
            "teaching_days_per_week": calendar.teaching_days_per_week,
            "exam_prep_days": calendar.exam_prep_days,
            "excluded_days": calendar.excluded_days,
            "buffer_slots": calendar.buffer_slots,
        },
    )
    return calendar


@transaction.atomic
def copy_calendar_from_batch(
    actor: Actor,
    *,
    university: University,
    source_batch: Batch,
    source_semester_number: int,
    target_batch: Batch,
    target_semester_number: int,
) -> UniversityTermCalendar:
    """Copy a university's calendar settings from another batch-semester (#36)."""
    policy.require(actor, Permission.MANAGE_CALENDARS)
    source = UniversityTermCalendar.objects.filter(
        university=university, batch=source_batch, semester_number=source_semester_number,
    ).first()
    if source is None:
        raise DomainError("No calendar found for the source batch and semester.",
                          code="source_calendar_missing")
    return upsert_term_calendar(
        actor,
        university=university,
        batch=target_batch,
        semester_number=target_semester_number,
        data={field: getattr(source, field) for field in CALENDAR_FIELDS},
    )
