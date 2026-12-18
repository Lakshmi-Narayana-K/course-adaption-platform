from datetime import date
from types import SimpleNamespace

from adaptation.constants.enums import SlotFeasibilityStatus
from adaptation.domain.slots import compute_calendar_capacity, compute_slot_feasibility
from adaptation.models import WorkingDayHoliday


def _cal(**overrides):
    defaults = {
        "start_date": date(2026, 7, 6),   # Monday
        "end_date": date(2026, 9, 25),    # Friday (12 full weeks = 60 Mon-Fri days)
        "teaching_days_per_week": 5,
        "exam_prep_days": 5,
        "excluded_days": 5,
        "buffer_slots": 4,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _course(**overrides):
    defaults = {
        "lecture_classes_per_week": 2,
        "tutorial_classes_per_week": 1,
        "practice_classes_per_week": 1,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _rollout(**overrides):
    defaults = {
        "estimated_slots_required": 38,
        "lecture_classes_per_week": None,
        "tutorial_classes_per_week": None,
        "practice_classes_per_week": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_calendar_capacity_respects_holidays_and_six_day_weeks():
    holidays = {date(2026, 7, 8)}  # Wednesday
    five_day = compute_calendar_capacity(
        start_date=date(2026, 7, 6), end_date=date(2026, 7, 19),
        teaching_days_per_week=5, exam_prep_days=1, excluded_days=1, holidays=holidays,
    )
    assert five_day.raw_working_days == 9
    assert five_day.net_teaching_days == 7
    assert five_day.teaching_weeks == 1.4

    six_day = compute_calendar_capacity(
        start_date=date(2026, 7, 6), end_date=date(2026, 7, 19),
        teaching_days_per_week=6, exam_prep_days=0, excluded_days=0, holidays=holidays,
    )
    assert six_day.raw_working_days == 11
    assert six_day.net_teaching_days == 11


def test_slot_feasibility_uses_course_default_ltp_and_university_override():
    # 60 working days - 5 exam - 5 excluded = 50 net days = 10 weeks * 4/wk = 40 base slots.
    # Calendar buffer = 4 -> total available = 44 slots.
    fits = compute_slot_feasibility(calendar=_cal(), course=_course(), rollout=_rollout())
    assert fits.status == SlotFeasibilityStatus.FITS
    assert fits.effective_ltp.source == "course_default"
    assert fits.effective_ltp.weekly_total == 4
    assert fits.base_available_slots == 40
    assert fits.total_available_slots == 44
    assert fits.delta == 2

    buffered = compute_slot_feasibility(
        calendar=_cal(), course=_course(), rollout=_rollout(estimated_slots_required=43),
    )
    assert buffered.status == SlotFeasibilityStatus.FITS_WITH_BUFFER
    assert buffered.delta == 1

    # University adopts a different LTP: 2-0-1 = 3/wk -> 10*3 = 30 base + 4 buffer = 34 (overflow)
    override_overflow = compute_slot_feasibility(
        calendar=_cal(), course=_course(),
        rollout=_rollout(
            estimated_slots_required=38,
            lecture_classes_per_week=2,
            tutorial_classes_per_week=0,
            practice_classes_per_week=1,
        ),
    )
    assert override_overflow.effective_ltp.source == "university_override"
    assert override_overflow.effective_ltp.weekly_total == 3
    assert override_overflow.base_available_slots == 30
    assert override_overflow.total_available_slots == 34
    assert override_overflow.status == SlotFeasibilityStatus.OVERFLOW
    assert override_overflow.delta == -4

    missing_cal = compute_slot_feasibility(calendar=None, course=_course(), rollout=_rollout())
    assert missing_cal.status == SlotFeasibilityStatus.UNCONFIGURED
    assert missing_cal.missing == ("university_term_calendar",)

    missing_ltp = compute_slot_feasibility(
        calendar=_cal(),
        course=_course(
            lecture_classes_per_week=0, tutorial_classes_per_week=0, practice_classes_per_week=0
        ),
        rollout=_rollout(),
    )
    assert missing_ltp.status == SlotFeasibilityStatus.UNCONFIGURED
    assert missing_ltp.missing == ("course_ltp",)


def test_course_ltp_term_calendar_and_rollout_override_api_end_to_end(world):
    csi = world.client(world.csi)
    univ = world.client(world.univ_a)
    content = world.client(world.content)
    program_ops = world.client(world.program_ops)

    # 1. Update course default LTP via API
    updated = csi.patch(f"/api/v1/courses/{world.course.pk}/", {
        "code": world.course.code,
        "title": world.course.title,
        "credits": 3.5,
        "lecture_classes_per_week": 2,
        "tutorial_classes_per_week": 1,
        "practice_classes_per_week": 1,
    }, format="json")
    assert updated.status_code == 200
    assert updated.data["weekly_ltp_classes"] == 4
    assert float(updated.data["credits"]) == 3.5

    # 2. Configure UniversityTermCalendar (CSI only)
    cal_payload = {
        "university_id": str(world.uni_a.pk),
        "term_id": str(world.term.pk),
        "start_date": "2026-07-06",
        "end_date": "2026-09-25",
        "teaching_days_per_week": 5,
        "exam_prep_days": 5,
        "excluded_days": 5,
        "buffer_slots": 4,
        "notes": "10 net teaching weeks",
    }
    assert univ.put("/api/v1/term-calendars/", cal_payload, format="json").status_code == 403
    assert content.put("/api/v1/term-calendars/", cal_payload, format="json").status_code == 403
    assert univ.get("/api/v1/term-calendars/").status_code == 403

    WorkingDayHoliday.objects.create(date=date(2026, 8, 15), name="Independence Day")  # Saturday
    WorkingDayHoliday.objects.create(date=date(2026, 7, 15), name="Mid-July Holiday")  # Wednesday

    saved_cal = csi.put("/api/v1/term-calendars/", cal_payload, format="json")
    assert saved_cal.status_code == 200
    # 60 Mon-Fri days - 1 Wed holiday = 59 raw; - 10 exam/excluded = 49 net days
    assert saved_cal.data["raw_working_days"] == 59
    assert saved_cal.data["net_teaching_days"] == 49
    assert saved_cal.data["teaching_weeks"] == 9.8

    listed = program_ops.get(f"/api/v1/term-calendars/?term={world.term.pk}")
    assert listed.status_code == 200
    assert len(listed.data) == 1

    # 3. Rollout detail starts unconfigured for required_slots until Content Team estimates slots
    rollout = world.send()
    world.act(rollout, world.univ_a, "approve")
    world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)

    initial = csi.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert initial["slot_feasibility"]["status"] == SlotFeasibilityStatus.ESTIMATE_MISSING
    assert initial["slot_feasibility"]["missing"] == ["required_slots"]
    assert initial["slot_feasibility"]["base_available_slots"] == 39

    # University sees neither slot_feasibility nor LTP override fields
    univ_detail = univ.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert univ_detail["slot_feasibility"] is None
    assert univ_detail["lecture_classes_per_week"] is None

    # 4. Content team enters required slots -> fits within base 39 slots
    fitted = content.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "estimated_slots_required": 38,
        "lecture_classes_per_week": 9,  # ignored for content team
    }, format="json")
    assert fitted.status_code == 200
    assert fitted.data["lecture_classes_per_week"] is None
    assert fitted.data["slot_feasibility"]["status"] == SlotFeasibilityStatus.FITS
    assert fitted.data["slot_feasibility"]["ltp"]["source"] == "course_default"

    # 5. CSI sets university-specific LTP override (2-0-1 = 3/wk -> floor(9.8 * 3) = 29 + 4 = 33)
    overridden = csi.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "lecture_classes_per_week": 2,
        "tutorial_classes_per_week": 0,
        "practice_classes_per_week": 1,
    }, format="json")
    assert overridden.status_code == 200
    sf = overridden.data["slot_feasibility"]
    assert sf["ltp"]["source"] == "university_override"
    assert sf["ltp"]["weekly_total"] == 3
    assert sf["base_available_slots"] == 29
    assert sf["total_available_slots"] == 33
    assert sf["status"] == SlotFeasibilityStatus.OVERFLOW
    assert sf["delta"] == -5

    # 6. CSI clears override back to null -> reverts to Course default LTP (fits again!)
    reverted = csi.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "lecture_classes_per_week": None,
        "tutorial_classes_per_week": None,
        "practice_classes_per_week": None,
    }, format="json")
    assert reverted.status_code == 200
    assert reverted.data["slot_feasibility"]["ltp"]["source"] == "course_default"
    assert reverted.data["slot_feasibility"]["status"] == SlotFeasibilityStatus.FITS
