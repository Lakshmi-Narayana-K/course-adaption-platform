from datetime import date

from django.conf import settings
from django.utils import timezone

from adaptation.domain.sla import SlaSnapshot, add_working_days, compute_sla
from adaptation.models import CourseRollout, WorkingDayHoliday


def holidays() -> set[date]:
    return set(WorkingDayHoliday.objects.values_list("date", flat=True))


def seconds_since(moment) -> int:
    return max(0, int((timezone.now() - moment).total_seconds()))


def edits_due_at(requested_at):
    """Working days and holidays are judged on the local (India) calendar date, not UTC's."""
    return add_working_days(
        timezone.localtime(requested_at),
        settings.SLA_DEFAULT_WORKING_DAYS,
        holidays(),
    )


def edit_sla_snapshot(rollout: CourseRollout, now=None) -> SlaSnapshot | None:
    """The open edit request's SLA, or None when the university isn't waiting on CSI."""
    if rollout.edits_due_at is None:
        return None
    return compute_sla(due_at=rollout.edits_due_at, now=now or timezone.now(),
                       at_risk_hours=settings.SLA_AT_RISK_HOURS)
