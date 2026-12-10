"""Working-day SLA for university edit requests.

The clock starts when the university requests edits and stops when the revision
is back with them (after the CSI Head approves it). Time spent waiting for the
Head counts against the SLA.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from adaptation.constants.enums import SlaStatus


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
    due_at: datetime
    remaining_seconds: int


def compute_sla(*, due_at: datetime, now: datetime, at_risk_hours: float,
                finished_at: datetime | None = None) -> SlaSnapshot:
    if finished_at is not None:
        remaining = int((due_at - finished_at).total_seconds())
        return SlaSnapshot(SlaStatus.MET if remaining >= 0 else SlaStatus.BREACHED, due_at,
                           remaining)
    remaining = int((due_at - now).total_seconds())
    if remaining < 0:
        status = SlaStatus.BREACHED
    elif remaining <= at_risk_hours * 3600:
        status = SlaStatus.AT_RISK
    else:
        status = SlaStatus.ON_TRACK
    return SlaSnapshot(status, due_at, remaining)
