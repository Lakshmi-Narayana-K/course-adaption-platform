from datetime import date

from django.conf import settings
from django.utils import timezone

from adaptation.domain.sla import SlaSnapshot, compute_sla
from adaptation.models import ChangeRequest, WorkingDayHoliday


def holidays() -> set[date]:
    return set(WorkingDayHoliday.objects.values_list("date", flat=True))


def seconds_since(moment) -> int:
    return max(0, int((timezone.now() - moment).total_seconds()))


def sla_snapshot(change_request: ChangeRequest, now=None) -> SlaSnapshot:
    return compute_sla(
        status=change_request.status,
        sla_due_at=change_request.sla_due_at,
        paused_total_sec=change_request.sla_paused_total_sec,
        paused_at=change_request.sla_paused_at,
        status_changed_at=change_request.status_changed_at,
        now=now or timezone.now(),
        at_risk_hours=settings.SLA_AT_RISK_HOURS,
    )
