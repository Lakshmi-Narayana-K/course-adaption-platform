"""Working-day SLA calculations.

The SLA clock starts when a request is logged, pauses while the request is
waiting on the university (or on hold), and stops when it reaches a terminal
status. Paused time pushes the effective due time forward.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from adaptation.constants.enums import (
    SLA_PAUSED_REQUEST_STATUSES,
    TERMINAL_REQUEST_STATUSES,
    SlaStatus,
)


def is_working_day(day: date, holidays: Collection[date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def add_working_days(start: datetime, working_days: int, holidays: Collection[date]) -> datetime:
    current = start
    added = 0
    while added < working_days:
        current += timedelta(days=1)
        if is_working_day(current.date(), holidays):
            added += 1
    return current


@dataclass(frozen=True)
class SlaSnapshot:
    status: str
    effective_due_at: datetime
    remaining_seconds: int
    paused_seconds: int


def paused_seconds(*, status: str, paused_total_sec: int, paused_at: datetime | None,
                   now: datetime) -> int:
    total = paused_total_sec
    if status in SLA_PAUSED_REQUEST_STATUSES and paused_at is not None:
        total += max(0, int((now - paused_at).total_seconds()))
    return total


def compute_sla(
    *,
    status: str,
    sla_due_at: datetime,
    paused_total_sec: int,
    paused_at: datetime | None,
    status_changed_at: datetime,
    now: datetime,
    at_risk_hours: float,
) -> SlaSnapshot:
    paused = paused_seconds(
        status=status, paused_total_sec=paused_total_sec, paused_at=paused_at, now=now
    )
    effective_due_at = sla_due_at + timedelta(seconds=paused)

    if status in TERMINAL_REQUEST_STATUSES:
        remaining = int((effective_due_at - status_changed_at).total_seconds())
        sla_status = SlaStatus.MET if remaining >= 0 else SlaStatus.BREACHED
        return SlaSnapshot(sla_status, effective_due_at, remaining, paused)

    remaining = int((effective_due_at - now).total_seconds())
    if remaining < 0:
        sla_status = SlaStatus.BREACHED
    elif status in SLA_PAUSED_REQUEST_STATUSES:
        sla_status = SlaStatus.PAUSED
    elif remaining <= at_risk_hours * 3600:
        sla_status = SlaStatus.AT_RISK
    else:
        sla_status = SlaStatus.ON_TRACK
    return SlaSnapshot(sla_status, effective_due_at, remaining, paused)


def apply_pause_bookkeeping(
    *, old_status: str, new_status: str, paused_total_sec: int, paused_at: datetime | None,
    now: datetime,
) -> tuple[int, datetime | None]:
    """Return the updated (paused_total_sec, paused_at) after a status change."""
    was_paused = old_status in SLA_PAUSED_REQUEST_STATUSES
    is_paused = new_status in SLA_PAUSED_REQUEST_STATUSES
    if was_paused and not is_paused:
        if paused_at is not None:
            paused_total_sec += max(0, int((now - paused_at).total_seconds()))
        return paused_total_sec, None
    if is_paused and not was_paused:
        return paused_total_sec, now
    return paused_total_sec, paused_at


def active_turnaround_seconds(
    *, created_at: datetime, completed_at: datetime, paused_total_sec: int
) -> int:
    return max(0, int((completed_at - created_at).total_seconds()) - paused_total_sec)
