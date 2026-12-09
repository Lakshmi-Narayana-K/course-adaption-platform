from decimal import Decimal

from django.db import IntegrityError, transaction

from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.exceptions import DomainError
from adaptation.models import Course, CourseRollout, SlotInfo, Term, University

SLOT_EDITABLE_FIELDS = ("allotted_hours", "content_hours", "self_learning_hours", "notes")
FIT_OK = "fits"
FIT_OVER = "over"
FIT_UNKNOWN = "unknown"


def fit_status(allotted_hours, content_hours) -> str:
    if allotted_hours is None:
        return FIT_UNKNOWN
    return FIT_OVER if Decimal(content_hours or 0) > Decimal(allotted_hours) else FIT_OK


def _validate_hours(data: dict) -> None:
    for field in ("allotted_hours", "content_hours", "self_learning_hours"):
        if field in data and data[field] is not None and Decimal(data[field]) < 0:
            raise DomainError("Hours cannot be negative.", code="invalid_hours")


@transaction.atomic
def upsert_slot(actor: Actor, *, university: University, course: Course, term: Term,
                data: dict) -> SlotInfo:
    policy.ensure_can_coordinate(actor)
    _validate_hours(data)
    defaults = {field: data[field] for field in SLOT_EDITABLE_FIELDS if field in data}
    try:
        slot, _ = SlotInfo.objects.update_or_create(
            university=university, course=course, term=term, defaults=defaults
        )
    except IntegrityError as error:
        raise DomainError("Allotted hours are required for a new slot.") from error
    return slot


@transaction.atomic
def update_slot(actor: Actor, slot: SlotInfo, data: dict) -> SlotInfo:
    policy.ensure_can_coordinate(actor)
    _validate_hours(data)
    for field in SLOT_EDITABLE_FIELDS:
        if field in data:
            setattr(slot, field, data[field])
    slot.save()
    return slot


def course_slot_fit(course: Course, term: Term, universities) -> list[dict]:
    """Per-university preview of whether a course fits the allotted slot for a term."""
    slots = {
        slot.university_id: slot
        for slot in SlotInfo.objects.filter(course=course, term=term)
    }
    rollouts = {
        rollout.university_id: rollout
        for rollout in CourseRollout.objects.filter(course=course, term=term)
    }
    rows = []
    for university in universities:
        slot = slots.get(university.pk)
        rollout = rollouts.get(university.pk)
        content_hours = slot.content_hours if slot else course.base_content_hours
        rows.append({
            "university_id": university.pk,
            "university_code": university.code,
            "university_name": university.name,
            "slot_id": slot.pk if slot else None,
            "allotted_hours": slot.allotted_hours if slot else None,
            "content_hours": content_hours,
            "self_learning_hours": slot.self_learning_hours if slot else None,
            "fit_status": fit_status(slot.allotted_hours if slot else None, content_hours),
            "rollout_id": rollout.pk if rollout else None,
            "rollout_status": rollout.status if rollout else None,
        })
    return rows
