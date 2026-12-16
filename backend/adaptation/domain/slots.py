"""Pure domain engine for LTP & university semester slot feasibility.

Replaces CSI's manual spreadsheet math:
- Counts calendar working days between a university's semester start & end dates
  (respecting 5-day vs 6-day teaching weeks and global WorkingDayHoliday rows).
- Subtracts exam prep days and university-specific excluded days (fests, breaks).
- Resolves effective weekly LTP (Lecture / Tutorial / Practice): uses the rollout's
  university-specific override if set, otherwise falls back to the Course default LTP.
- Computes teaching weeks and base available slots:
      base_available_slots = floor((net_teaching_days / teaching_days_per_week) * weekly_ltp)
- Compares required slots against base capacity and base + calendar buffer slots.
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
class EffectiveLtp:
    lecture: int
    tutorial: int
    practice: int
    weekly_total: int
    source: str  # "university_override" | "course_default"


def resolve_effective_ltp(course, rollout) -> EffectiveLtp:
    """Use rollout-level university LTP override when set, otherwise Course default LTP."""
    r_l = getattr(rollout, "lecture_classes_per_week", None)
    r_t = getattr(rollout, "tutorial_classes_per_week", None)
    r_p = getattr(rollout, "practice_classes_per_week", None)
    has_override = any(val is not None for val in (r_l, r_t, r_p))
    lecture = int(r_l if r_l is not None else (getattr(course, "lecture_classes_per_week", 0) or 0))
    tutorial = int(
        r_t if r_t is not None else (getattr(course, "tutorial_classes_per_week", 0) or 0)
    )
    practice = int(
        r_p if r_p is not None else (getattr(course, "practice_classes_per_week", 0) or 0)
    )
    return EffectiveLtp(
        lecture=lecture,
        tutorial=tutorial,
        practice=practice,
        weekly_total=lecture + tutorial + practice,
        source="university_override" if has_override else "course_default",
    )


@dataclass(frozen=True)
class SlotFeasibility:
    status: str
    status_display: str
    missing: tuple[str, ...]
    raw_working_days: int | None
    net_teaching_days: int | None
    teaching_days_per_week: int | None
    teaching_weeks: float | None
    effective_ltp: EffectiveLtp
    base_available_slots: int | None
    buffer_slots: int
    total_available_slots: int | None
    required_slots: int | None
    delta: int | None


def compute_slot_feasibility(
    *,
    calendar,
    course,
    rollout,
    holidays: Collection[date] = (),
) -> SlotFeasibility:
    """Compute slot feasibility for a rollout using effective LTP and university term calendar."""
    ltp = resolve_effective_ltp(course, rollout)
    rollout_estimate = getattr(rollout, "estimated_slots_required", None)
    required_slots = int(rollout_estimate) if rollout_estimate is not None else None
    buffer_slots = int(calendar.buffer_slots) if calendar is not None else 0

    missing: list[str] = []
    if calendar is None:
        missing.append("university_term_calendar")
    if ltp.weekly_total <= 0:
        missing.append("course_ltp")
    if required_slots is None:
        missing.append("required_slots")

    if calendar is None:
        return SlotFeasibility(
            status=SlotFeasibilityStatus.UNCONFIGURED,
            status_display=SlotFeasibilityStatus.UNCONFIGURED.label,
            missing=tuple(missing),
            raw_working_days=None,
            net_teaching_days=None,
            teaching_days_per_week=None,
            teaching_weeks=None,
            effective_ltp=ltp,
            base_available_slots=None,
            buffer_slots=0,
            total_available_slots=None,
            required_slots=required_slots,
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

    if ltp.weekly_total <= 0:
        return SlotFeasibility(
            status=SlotFeasibilityStatus.UNCONFIGURED,
            status_display=SlotFeasibilityStatus.UNCONFIGURED.label,
            missing=tuple(missing),
            raw_working_days=capacity.raw_working_days,
            net_teaching_days=capacity.net_teaching_days,
            teaching_days_per_week=calendar.teaching_days_per_week,
            teaching_weeks=capacity.teaching_weeks,
            effective_ltp=ltp,
            base_available_slots=None,
            buffer_slots=buffer_slots,
            total_available_slots=None,
            required_slots=required_slots,
            delta=None,
        )

    days_per_week = max(1, min(7, calendar.teaching_days_per_week))
    base_available = math.floor((capacity.net_teaching_days / days_per_week) * ltp.weekly_total)
    total_available = base_available + buffer_slots

    if required_slots is None:
        status_choice = SlotFeasibilityStatus.ESTIMATE_MISSING
        return SlotFeasibility(
            status=status_choice,
            status_display=status_choice.label,
            missing=("required_slots",),
            raw_working_days=capacity.raw_working_days,
            net_teaching_days=capacity.net_teaching_days,
            teaching_days_per_week=calendar.teaching_days_per_week,
            teaching_weeks=capacity.teaching_weeks,
            effective_ltp=ltp,
            base_available_slots=base_available,
            buffer_slots=buffer_slots,
            total_available_slots=total_available,
            required_slots=None,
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
        effective_ltp=ltp,
        base_available_slots=base_available,
        buffer_slots=buffer_slots,
        total_available_slots=total_available,
        required_slots=required_slots,
        delta=delta,
    )
