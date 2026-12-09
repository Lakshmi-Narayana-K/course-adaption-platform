from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from freezegun import freeze_time

from adaptation.constants.enums import ChangeRequestStatus, SlaStatus
from adaptation.domain.sla import (
    active_turnaround_seconds,
    add_working_days,
    apply_pause_bookkeeping,
    compute_sla,
)
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors.common import sla_snapshot
from adaptation.models import WorkingDayHoliday

IST = ZoneInfo("Asia/Kolkata")
FRIDAY = datetime(2026, 7, 10, 10, 0, tzinfo=IST)


def test_add_working_days_skips_weekend():
    assert add_working_days(FRIDAY, 2, set()) == datetime(2026, 7, 14, 10, 0, tzinfo=IST)


def test_add_working_days_skips_holidays():
    holidays = {date(2026, 7, 13)}
    assert add_working_days(FRIDAY, 2, holidays) == datetime(2026, 7, 15, 10, 0, tzinfo=IST)


def _sla(status, *, due_in_hours, now=FRIDAY, paused_total_sec=0, paused_at=None):
    return compute_sla(
        status=status, sla_due_at=now + timedelta(hours=due_in_hours),
        paused_total_sec=paused_total_sec, paused_at=paused_at,
        status_changed_at=now, now=now, at_risk_hours=8,
    )


@pytest.mark.parametrize(
    ("status", "due_in_hours", "expected"),
    [
        (ChangeRequestStatus.OPEN, 24, SlaStatus.ON_TRACK),
        (ChangeRequestStatus.OPEN, 6, SlaStatus.AT_RISK),
        (ChangeRequestStatus.OPEN, -1, SlaStatus.BREACHED),
        (ChangeRequestStatus.SENT_FOR_REVIEW, 24, SlaStatus.PAUSED),
        (ChangeRequestStatus.RESOLVED, 1, SlaStatus.MET),
        (ChangeRequestStatus.REJECTED, -1, SlaStatus.BREACHED),
    ],
)
def test_compute_sla_statuses(status, due_in_hours, expected):
    assert _sla(status, due_in_hours=due_in_hours).status == expected


def test_paused_time_extends_the_due_time():
    snapshot = _sla(ChangeRequestStatus.SENT_FOR_REVIEW, due_in_hours=-5,
                    paused_at=FRIDAY - timedelta(hours=10))
    assert snapshot.status == SlaStatus.PAUSED
    assert snapshot.paused_seconds == 10 * 3600


def test_pause_bookkeeping_accumulates_and_clears():
    total, paused_at = apply_pause_bookkeeping(
        old_status=ChangeRequestStatus.OPEN, new_status=ChangeRequestStatus.SENT_FOR_REVIEW,
        paused_total_sec=0, paused_at=None, now=FRIDAY,
    )
    assert (total, paused_at) == (0, FRIDAY)
    total, paused_at = apply_pause_bookkeeping(
        old_status=ChangeRequestStatus.SENT_FOR_REVIEW, new_status=ChangeRequestStatus.OPEN,
        paused_total_sec=total, paused_at=paused_at, now=FRIDAY + timedelta(hours=3),
    )
    assert (total, paused_at) == (3 * 3600, None)


def test_active_turnaround_excludes_paused_time():
    assert active_turnaround_seconds(created_at=FRIDAY, completed_at=FRIDAY + timedelta(hours=5),
                                     paused_total_sec=3600) == 4 * 3600


def test_request_sla_is_two_working_days_and_pauses_while_with_university(world):
    WorkingDayHoliday.objects.create(date=date(2026, 7, 13), name="Holiday")
    rollout = world.share()
    with freeze_time(FRIDAY):
        cr = world.change_request(rollout)
    assert cr.sla_due_at == datetime(2026, 7, 15, 10, 0, tzinfo=IST)

    with freeze_time(FRIDAY + timedelta(hours=1)):
        cr = world.send_for_review(cr)
    assert cr.sla_paused_at is not None
    with freeze_time(FRIDAY + timedelta(days=10)):
        assert sla_snapshot(cr).status == SlaStatus.PAUSED
        cr = cr_ops.transition_change_request(world.actor(world.univ_a), cr,
                                              action="request_changes", reason="Need more")
        assert cr.sla_paused_total_sec == int(timedelta(days=10, hours=-1).total_seconds())
        assert sla_snapshot(cr).status == SlaStatus.ON_TRACK
