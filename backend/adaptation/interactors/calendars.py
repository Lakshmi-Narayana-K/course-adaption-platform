from django.db import transaction

from adaptation.constants.enums import AuditEntityType
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.audit import record_audit
from adaptation.exceptions import DomainError
from adaptation.models import Term, University, UniversityTermCalendar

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
    actor: Actor, *, university: University, term: Term, data: dict
) -> UniversityTermCalendar:
    """Create or update a university's semester teaching calendar (CSI only)."""
    policy.require(actor, Permission.MANAGE_ROLLOUTS)
    start_date = data["start_date"]
    end_date = data["end_date"]
    if end_date < start_date:
        raise DomainError("End date must be on or after the start date.", code="invalid_dates")
    days_per_week = data.get("teaching_days_per_week", 5)
    if days_per_week < 1 or days_per_week > 6:
        raise DomainError("Teaching days per week must be between 1 and 6.", code="invalid_days")

    existing = UniversityTermCalendar.objects.filter(university=university, term=term).first()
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
    calendar, created = UniversityTermCalendar.objects.update_or_create(
        university=university, term=term, defaults=defaults
    )
    record_audit(
        entity_type=AuditEntityType.TERM_CALENDAR,
        actor_user=actor.user,
        event_type="term_calendar_created" if created else "term_calendar_updated",
        before=before,
        after={
            "university_code": university.code,
            "term_code": term.code,
            "start_date": calendar.start_date.isoformat(),
            "end_date": calendar.end_date.isoformat(),
            "teaching_days_per_week": calendar.teaching_days_per_week,
            "exam_prep_days": calendar.exam_prep_days,
            "excluded_days": calendar.excluded_days,
            "buffer_slots": calendar.buffer_slots,
        },
    )
    return calendar
