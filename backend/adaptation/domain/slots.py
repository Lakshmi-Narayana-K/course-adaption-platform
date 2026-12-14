"""Pure domain engine for LDP & university semester slot feasibility.

Replaces CSI's manual spreadsheet math:
- Counts calendar working days between a university's semester start & end dates
  (respecting 5-day vs 6-day teaching weeks and global WorkingDayHoliday rows).
- Subtracts exam prep days and university-specific excluded days (fests, breaks).
- Computes teaching weeks and base available slots:
      base_available_slots = floor((net_teaching_days / teaching_days_per_week) * weekly_ldp)
- Compares required slots (rollout estimate, falling back to course default) against
  base capacity and base + calendar buffer + per-rollout extra buffer slots.
"""

import math
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta

from adaptation.constants.enums import SlotFeasibilityStatus


def count_calendar_working_days(
    start_date: date,
    end_date: date,
    *,
    teaching_days_per_week: int = 5,
    holidays: Collection[date] = (),
) -> int:
    """Count inclusive teaching weekdays between start_date and end_date excluding holidays."""
    if end_date < start_date:
        return 0
    days_per_week = max(1, min(7, teaching_days_per_week))
    holiday_set = set(holidays)
    count = 0
    current = start_date
    while current <= end_date:
        if current.weekday() < days_per_week and current not in holiday_set:
            count += 1
        current += timedelta(days=1)
    return count


@dataclass(frozen=True)
class CalendarCapacity:
    raw_working_days: int
    net_teaching_days: int
    teaching_weeks: float


def compute_calendar_capacity(
    *,
    start_date: date,
    end_date: date,
    teaching_days_per_week: int,
    exam_prep_days: int,
    excluded_days: int,
    holidays: Collection[date] = (),
) -> CalendarCapacity:
    days_per_week = max(1, min(7, teaching_days_per_week))
    raw = count_calendar_working_days(
        start_date, end_date, teaching_days_per_week=days_per_week, holidays=holidays
    )
    net = max(0, raw - max(0, exam_prep_days) - max(0, excluded_days))
    weeks = round(net / days_per_week, 2)
    return CalendarCapacity(raw_working_days=raw, net_teaching_days=net, teaching_weeks=weeks)


@dataclass(frozen=True)
class SlotFeasibility:
    status: str
    status_display: str
    missing: tuple[str, ...]
    raw_working_days: int | None
    net_teaching_days: int | None
    teaching_days_per_week: int | None
    teaching_weeks: float | None
    weekly_ldp_classes: int
    base_available_slots: int | None
    calendar_buffer_slots: int
    rollout_buffer_slots: int
    total_buffer_slots: int
    total_available_slots: int | None
    required_slots: int | None
    required_source: str | None
    delta: int | None


def compute_slot_feasibility(
    *,
    calendar,
    course,
    rollout,
    holidays: Collection[date] = (),
) -> SlotFeasibility:
    """Compute slot feasibility for a rollout using its course LDP and university term calendar."""
    weekly_ldp = int(getattr(course, "weekly_ldp_classes", 0) or 0)
    rollout_estimate = getattr(rollout, "estimated_slots_required", None)
    course_default = getattr(course, "default_estimated_slots", None)
    if rollout_estimate is not None:
        required_slots = int(rollout_estimate)
        required_source = "rollout_estimate"
    elif course_default is not None:
        required_slots = int(course_default)
        required_source = "course_default"
    else:
        required_slots = None
        required_source = None

    rollout_buffer = int(getattr(rollout, "extra_buffer_slots", 0) or 0)
    calendar_buffer = int(calendar.buffer_slots) if calendar is not None else 0
    total_buffer = calendar_buffer + rollout_buffer

    missing: list[str] = []
    if calendar is None:
        missing.append("university_term_calendar")
    if weekly_ldp <= 0:
        missing.append("course_ldp")

    if calendar is None:
        if required_slots is None:
            missing.append("required_slots")
        return SlotFeasibility(
            status=SlotFeasibilityStatus.UNCONFIGURED,
            status_display=SlotFeasibilityStatus.UNCONFIGURED.label,
            missing=tuple(missing),
            raw_working_days=None,
            net_teaching_days=None,
            teaching_days_per_week=None,
            teaching_weeks=None,
            weekly_ldp_classes=weekly_ldp,
            base_available_slots=None,
            calendar_buffer_slots=0,
            rollout_buffer_slots=rollout_buffer,
            total_buffer_slots=rollout_buffer,
            total_available_slots=None,
            required_slots=required_slots,
            required_source=required_source,
            delta=None,
        )

    capacity = compute_calendar_capacity(
        start_date=calendar.start_date,
        end_date=calendar.end_date,
        teaching_days_per_week=calendar.teaching_days_per_week,
        exam_prep_days=calendar.exam_prep_days,
        excluded_days=calendar.excluded_days,
        holidays=holidays,
    )

    if weekly_ldp <= 0:
        if required_slots is None:
            missing.append("required_slots")
        return SlotFeasibility(
            status=SlotFeasibilityStatus.UNCONFIGURED,
            status_display=SlotFeasibilityStatus.UNCONFIGURED.label,
            missing=tuple(missing),
            raw_working_days=capacity.raw_working_days,
            net_teaching_days=capacity.net_teaching_days,
            teaching_days_per_week=calendar.teaching_days_per_week,
            teaching_weeks=capacity.teaching_weeks,
            weekly_ldp_classes=weekly_ldp,
            base_available_slots=None,
            calendar_buffer_slots=calendar_buffer,
            rollout_buffer_slots=rollout_buffer,
            total_buffer_slots=total_buffer,
            total_available_slots=None,
            required_slots=required_slots,
            required_source=required_source,
            delta=None,
        )

    days_per_week = max(1, min(7, calendar.teaching_days_per_week))
    base_available = math.floor((capacity.net_teaching_days / days_per_week) * weekly_ldp)
    total_available = base_available + total_buffer

    if required_slots is None:
        return SlotFeasibility(
            status=SlotFeasibilityStatus.UNCONFIGURED,
            status_display=SlotFeasibilityStatus.UNCONFIGURED.label,
            missing=("required_slots",),
            raw_working_days=capacity.raw_working_days,
            net_teaching_days=capacity.net_teaching_days,
            teaching_days_per_week=calendar.teaching_days_per_week,
            teaching_weeks=capacity.teaching_weeks,
            weekly_ldp_classes=weekly_ldp,
            base_available_slots=base_available,
            calendar_buffer_slots=calendar_buffer,
            rollout_buffer_slots=rollout_buffer,
            total_buffer_slots=total_buffer,
            total_available_slots=total_available,
            required_slots=None,
            required_source=None,
            delta=None,
        )

    if required_slots <= base_available:
        status_choice = SlotFeasibilityStatus.FITS
        delta = base_available - required_slots
    elif required_slots <= total_available:
        status_choice = SlotFeasibilityStatus.FITS_WITH_BUFFER
        delta = total_available - required_slots
    else:
        status_choice = SlotFeasibilityStatus.OVERFLOW
        delta = total_available - required_slots

    return SlotFeasibility(
        status=status_choice,
        status_display=status_choice.label,
        missing=(),
        raw_working_days=capacity.raw_working_days,
        net_teaching_days=capacity.net_teaching_days,
        teaching_days_per_week=calendar.teaching_days_per_week,
        teaching_weeks=capacity.teaching_weeks,
        weekly_ldp_classes=weekly_ldp,
        base_available_slots=base_available,
        calendar_buffer_slots=calendar_buffer,
        rollout_buffer_slots=rollout_buffer,
        total_buffer_slots=total_buffer,
        total_available_slots=total_available,
        required_slots=required_slots,
        required_source=required_source,
        delta=delta,
    )
