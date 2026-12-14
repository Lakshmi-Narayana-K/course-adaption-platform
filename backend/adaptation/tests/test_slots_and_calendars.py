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
    defaults = {"weekly_ldp_classes": 4, "default_estimated_slots": 36}
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _rollout(**overrides):
    defaults = {"estimated_slots_required": None, "extra_buffer_slots": 0}
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_calendar_capacity_respects_holidays_and_six_day_weeks():
    # 2026-07-06 (Mon) to 2026-07-19 (Sun) -> 2 weeks: 10 Mon-Fri days, 12 Mon-Sat days.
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


def test_slot_feasibility_classifies_fits_buffer_overflow_and_unconfigured():
    # 60 working days - 5 exam - 5 excluded = 50 net days = 10 weeks * 4/wk = 40 base slots.
    # Calendar buffer = 4 -> total available = 44 slots.
    fits = compute_slot_feasibility(
        calendar=_cal(), course=_course(default_estimated_slots=38), rollout=_rollout(),
    )
    assert fits.status == SlotFeasibilityStatus.FITS
    assert fits.base_available_slots == 40
    assert fits.total_available_slots == 44
    assert fits.required_slots == 38
    assert fits.required_source == "course_default"
    assert fits.delta == 2

    buffered = compute_slot_feasibility(
        calendar=_cal(), course=_course(), rollout=_rollout(estimated_slots_required=43),
    )
    assert buffered.status == SlotFeasibilityStatus.FITS_WITH_BUFFER
    assert buffered.required_source == "rollout_estimate"
    assert buffered.delta == 1

    overflow = compute_slot_feasibility(
        calendar=_cal(), course=_course(),
        rollout=_rollout(estimated_slots_required=48, extra_buffer_slots=2),
    )
    assert overflow.status == SlotFeasibilityStatus.OVERFLOW
    assert overflow.total_available_slots == 46
    assert overflow.delta == -2

    missing_cal = compute_slot_feasibility(calendar=None, course=_course(), rollout=_rollout())
    assert missing_cal.status == SlotFeasibilityStatus.UNCONFIGURED
    assert missing_cal.missing == ("university_term_calendar",)

    missing_ldp = compute_slot_feasibility(
        calendar=_cal(), course=_course(weekly_ldp_classes=0), rollout=_rollout(),
    )
    assert missing_ldp.status == SlotFeasibilityStatus.UNCONFIGURED
    assert missing_ldp.missing == ("course_ldp",)


def test_course_ldp_term_calendar_and_slot_planning_api_end_to_end(world):
    csi = world.client(world.csi)
    univ = world.client(world.univ_a)
    content = world.client(world.content)
    program_ops = world.client(world.program_ops)

    # 1. Update course LDP fields via API
    updated = csi.patch(f"/api/v1/courses/{world.course.pk}/", {
        "code": world.course.code,
        "title": world.course.title,
        "credits": 4,
        "lecture_classes_per_week": 2,
        "theory_classes_per_week": 1,
        "practice_classes_per_week": 1,
        "default_estimated_slots": 38,
    }, format="json")
    assert updated.status_code == 200
    assert updated.data["weekly_ldp_classes"] == 4
    assert updated.data["credits"] == 4
    assert updated.data["default_estimated_slots"] == 38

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

    # 3. Rollout detail includes live slot_feasibility for internal roles, masked for university
    rollout = world.send()
    world.act(rollout, world.univ_a, "approve")
    world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)

    # base = floor(9.8 * 4) = 39; default required = 38 -> fits!
    csi_detail = csi.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert csi_detail["slot_feasibility"]["status"] == SlotFeasibilityStatus.FITS
    assert csi_detail["slot_feasibility"]["base_available_slots"] == 39
    assert csi_detail["slot_feasibility"]["total_available_slots"] == 43

    # University sees neither slot_feasibility nor extra_buffer_slots
    univ_detail = univ.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert univ_detail["slot_feasibility"] is None
    assert univ_detail["extra_buffer_slots"] is None

    # 4. Content team updates estimated_slots_required via slot-planning -> overflow
    over = content.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "estimated_slots_required": 45,
        "extra_buffer_slots": 99,  # ignored for content team
    }, format="json")
    assert over.status_code == 200
    assert over.data["extra_buffer_slots"] == 0
    assert over.data["slot_feasibility"]["status"] == SlotFeasibilityStatus.OVERFLOW
    assert over.data["slot_feasibility"]["delta"] == -2

    # 5. CSI negotiates 3 extra buffer slots -> fits_with_buffer!
    buffered = csi.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "extra_buffer_slots": 3,
        "available_slots_note": "Dean approved 3 Saturday make-up slots",
    }, format="json")
    assert buffered.status_code == 200
    assert buffered.data["extra_buffer_slots"] == 3
    assert buffered.data["slot_feasibility"]["status"] == SlotFeasibilityStatus.FITS_WITH_BUFFER
    assert buffered.data["slot_feasibility"]["total_available_slots"] == 46
    assert buffered.data["slot_feasibility"]["delta"] == 1
