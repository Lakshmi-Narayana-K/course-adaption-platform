from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from freezegun import freeze_time

from adaptation.constants.enums import SlaStatus
from adaptation.domain.sla import add_working_days, compute_sla
from adaptation.interactors.common import edit_sla_snapshot
from adaptation.models import WorkingDayHoliday

IST = ZoneInfo("Asia/Kolkata")
FRIDAY = datetime(2026, 7, 10, 10, 0, tzinfo=IST)


def test_add_working_days_skips_weekend():
    assert add_working_days(FRIDAY, 2, set()) == datetime(2026, 7, 14, 10, 0, tzinfo=IST)


def test_add_working_days_skips_holidays():
    holidays = {date(2026, 7, 13)}
    assert add_working_days(FRIDAY, 2, holidays) == datetime(2026, 7, 15, 10, 0, tzinfo=IST)


@pytest.mark.parametrize(
    ("due_in_hours", "finished", "expected"),
    [
        (24, False, SlaStatus.ON_TRACK),
        (6, False, SlaStatus.AT_RISK),
        (-1, False, SlaStatus.BREACHED),
        (1, True, SlaStatus.MET),
        (-1, True, SlaStatus.BREACHED),
    ],
)
def test_compute_sla_statuses(due_in_hours, finished, expected):
    snapshot = compute_sla(due_at=FRIDAY + timedelta(hours=due_in_hours), now=FRIDAY,
                           at_risk_hours=8, finished_at=FRIDAY if finished else None)
    assert snapshot.status == expected


def test_edit_sla_runs_two_working_days_including_the_heads_review(world):
    WorkingDayHoliday.objects.create(date=date(2026, 7, 13), name="Holiday")
    rollout = world.send()
    with freeze_time(FRIDAY):
        rollout = world.act(rollout, world.univ_a, "request_edits", "Shorter labs")
    assert rollout.edits_due_at == datetime(2026, 7, 15, 11, 59, tzinfo=IST)

    world.version(rollout)
    with freeze_time(FRIDAY + timedelta(hours=1)):
        rollout = world.act(rollout, world.csi, "submit_to_csi_head")
    with freeze_time(FRIDAY + timedelta(days=10)):
        assert edit_sla_snapshot(rollout).status == SlaStatus.BREACHED
        rollout = world.act(rollout, world.head, "approve_and_send")
    assert edit_sla_snapshot(rollout) is None


def test_edit_sla_counts_working_days_on_the_india_calendar(world):
    """Monday 01:00 IST is still Sunday in UTC; the request must count from Monday."""
    rollout = world.send()
    monday_early = datetime(2026, 7, 13, 1, 0, tzinfo=IST)
    with freeze_time(monday_early.astimezone(ZoneInfo("UTC"))):
        rollout = world.act(rollout, world.univ_a, "request_edits", "Shorter labs")
    assert rollout.edits_due_at == datetime(2026, 7, 15, 11, 59, tzinfo=IST)


def test_edit_sla_requested_on_a_weekend_is_due_two_working_days_later(world):
    rollout = world.send()
    saturday = datetime(2026, 7, 11, 23, 30, tzinfo=IST)
    with freeze_time(saturday):
        rollout = world.act(rollout, world.univ_a, "request_edits", "Shorter labs")
    assert rollout.edits_due_at == datetime(2026, 7, 14, 11, 59, tzinfo=IST)
