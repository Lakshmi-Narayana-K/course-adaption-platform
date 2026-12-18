"""End-to-end backend tests covering E2E report items #5–#15, #24, #30, #32, and #33–#44."""

from datetime import date, timedelta

import pytest

from adaptation.constants.enums import ReviewStatus, RolloutStatus
from adaptation.exceptions import DomainError
from adaptation.interactors import batches as batch_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors import rollouts as rollout_ops
from adaptation.models import Batch, Course, UniversityTermCalendar


def test_5_test_data_course_cannot_be_sent_or_requested(world):
    test_course = course_ops.create_course(
        world.actor(world.csi),
        program=world.program,
        data={
            "code": "TST901",
            "title": "Testing Sandbox",
            "lecture_classes_per_week": 2,
            "tutorial_classes_per_week": 0,
            "practice_classes_per_week": 2,
            "is_test_data": True,
        },
    )
    assert test_course.is_test_data is True
    with pytest.raises(DomainError) as exc:
        rollout_ops.raise_for_approval(
            world.actor(world.csi),
            course=test_course,
            universities=[world.uni_a],
            term=world.term,
        )
    assert exc.value.code == "test_course_blocked"
    with pytest.raises(DomainError) as exc2:
        rollout_ops.request_adaptation(
            world.actor(world.univ_a),
            course=test_course,
            term=world.term,
        )
    assert exc2.value.code == "test_course_blocked"
    # University catalog hides test_data courses
    univ_codes = [c["code"] for c in world.client(world.univ_a).get("/api/v1/courses/").data]
    assert "TST901" not in univ_codes


def test_7_and_8_course_edit_changes_requested_forces_head_resubmission(world):
    course = world.course
    # Coordinator proposes edit to CSI Head
    course_ops.update_course(
        world.actor(world.csi),
        course,
        {"title": "Python Proposed"},
        ask_csi_head=True,
    )
    proposal = course.edit_proposals.first()
    assert proposal.status == ReviewStatus.AWAITING_CSI_HEAD
    course_ops.review_course_edit(
        world.actor(world.head), proposal, action="request_changes", note="Use full name",
    )
    course.refresh_from_db()
    # Even if coordinator sends ask_csi_head=False, resubmission is forced back to Head
    course_ops.update_course(
        world.actor(world.csi),
        course,
        {"title": "Python Programming Foundations"},
        ask_csi_head=False,
    )
    course.refresh_from_db()
    assert course.title == "Python"  # not applied directly
    latest = course.edit_proposals.first()
    assert latest.status == ReviewStatus.AWAITING_CSI_HEAD
    assert latest.proposed_data["title"] == "Python Programming Foundations"


def test_11_dashboard_waiting_on_csi_matches_breakdown_sum(world):
    # Create rollouts across multiple CSI waiting states
    r1 = world.send(world.uni_a)
    world.act(r1, world.univ_a, "request_edits", "Fix unit 2")
    r2 = world.send(world.uni_b)
    world.act(r2, world.univ_b, "approve")
    r3 = world.raise_rollout(world.uni_c)
    world.act(r3, world.head, "request_changes", "Check syllabus")

    data = world.client(world.csi).get("/api/v1/dashboard/").data
    breakdown = data["waiting_on_csi_breakdown"]
    assert set(breakdown.keys()) == {
        "edits_open",
        "to_hand_over",
        "sequence_reviews",
        "head_changes_requested",
        "preparing",
        "adaptation_requests",
        "course_edits_sent_back",
    }
    assert sum(breakdown.values()) == data["waiting_on"]["csi_team"]
    assert breakdown["edits_open"] == 1
    assert breakdown["to_hand_over"] == 1
    assert breakdown["head_changes_requested"] == 1


def test_13_bos_meeting_date_rejects_future_date(world):
    rollout = world.send()
    future = date.today() + timedelta(days=30)
    res = world.client(world.univ_a).post(
        f"/api/v1/rollouts/{rollout.pk}/transition/",
        {"action": "approve", "bos_meeting_date": str(future)},
        format="json",
    )
    assert res.status_code == 400
    assert res.data["code"] == "future_bos_date"


def test_14_credits_computed_from_ltp_and_overridable_with_note(world):
    # DB201 2-0-1 -> 2.5
    c = course_ops.create_course(
        world.actor(world.csi),
        program=world.program,
        data={
            "code": "DB999",
            "title": "Databases",
            "lecture_classes_per_week": 2,
            "tutorial_classes_per_week": 0,
            "practice_classes_per_week": 1,
        },
    )
    assert float(c.credits) == 2.5

    # Override without note fails
    with pytest.raises(DomainError) as exc:
        course_ops.update_course(world.actor(world.csi), c, {"credits": 3})
    assert exc.value.code == "credits_override_note_required"

    # Override with note succeeds
    updated = course_ops.update_course(
        world.actor(world.csi),
        c,
        {"credits": 3, "credits_override_note": "University credit policy"},
    )
    assert float(updated.credits) == 3.0
    assert updated.credits_override_note == "University credit policy"


def test_15_platform_admin_can_edit_calendars(world):
    res = world.client(world.platform).put(
        "/api/v1/term-calendars/",
        {
            "university_id": str(world.uni_a.pk),
            "term_id": str(world.term.pk),
            "start_date": "2027-01-10",
            "end_date": "2027-05-15",
            "teaching_days_per_week": 5,
            "exam_prep_days": 5,
            "excluded_days": 5,
            "buffer_slots": 4,
        },
        format="json",
    )
    assert res.status_code == 200
    assert res.data["teaching_days_per_week"] == 5


def test_24_delivery_scope_mine_filters_by_assigned_universities(world):
    # Assign uni_a to csi, uni_b to head
    world.uni_a.default_coordinator = world.csi
    world.uni_a.save(update_fields=["default_coordinator"])
    world.uni_b.default_coordinator = world.head
    world.uni_b.save(update_fields=["default_coordinator"])
    r_a = world.send(world.uni_a)
    r_b = world.send(world.uni_b)
    for r, u in ((r_a, world.univ_a), (r_b, world.univ_b)):
        world.act(r, u, "approve")
        world.act(r, world.csi, "hand_over_to_content", content_team=world.team)
        world.act(
            r, world.content, "submit_prod_sequence",
            prod_sequence_url="https://docs.google.com/spreadsheets/d/test",
            estimated_slots_required=20,
        )
        world.act(r, world.csi, "hand_over_to_program_ops")

    mine = world.client(world.csi).get("/api/v1/delivery/rollouts/?scope=mine").data
    all_rows = world.client(world.csi).get("/api/v1/delivery/rollouts/?scope=all").data
    assert [row["id"] for row in mine] == [str(r_a.pk)]
    assert len(all_rows) == 2


def test_30_user_brief_exposes_role_and_university(world):
    rollout = world.send(world.uni_a)
    txs = world.client(world.csi).get(f"/api/v1/audit-logs/?rollout={rollout.pk}").data
    assert len(txs) >= 1
    actor = txs[0]["actor"]
    assert "role_display" in actor
    assert "university_code" in actor


def test_33_to_44_batches_curriculum_parallel_rollouts_copy_calendar_close_semester(world):
    head = world.client(world.head)
    # #33 Create Batch 3 and Batch 4
    b3_res = head.post(
        "/api/v1/batches/",
        {
            "name": "Batch 3",
            "intake_year": 2025,
            "start_date": "2025-07-01",
            "total_semesters": 8,
            "current_semester_number": 4,
            "university_ids": [str(world.uni_a.pk), str(world.uni_b.pk)],
        },
        format="json",
    )
    assert b3_res.status_code == 201
    b3_id = b3_res.data["id"]

    b4_res = head.post(
        "/api/v1/batches/",
        {
            "name": "Batch 4",
            "intake_year": 2026,
            "start_date": "2026-07-01",
            "total_semesters": 8,
            "current_semester_number": 2,
            "university_ids": [str(world.uni_a.pk)],
        },
        format="json",
    )
    assert b4_res.status_code == 201
    b4_id = b4_res.data["id"]

    # #38 Set curriculum map for Batch 3 Sem 4 and Sem 5
    curr_res = head.put(
        f"/api/v1/batches/{b3_id}/curriculum/",
        {"semester_number": 4, "course_ids": [str(world.course.pk)]},
        format="json",
    )
    assert curr_res.status_code == 200
    assert any(
        entry["semester_number"] == 4
        and any(str(c["course_id"]) == str(world.course.pk) for c in entry["courses"])
        for entry in curr_res.data["curriculum"]
    )

    head.put(
        f"/api/v1/batches/{b3_id}/curriculum/",
        {"semester_number": 5, "course_ids": [str(world.course.pk)]},
        format="json",
    )

    # #36 Calendar per university × batch × semester + copy from another batch
    cal_res = head.put(
        "/api/v1/term-calendars/",
        {
            "university_id": str(world.uni_a.pk),
            "batch_id": b3_id,
            "semester_number": 4,
            "start_date": "2027-01-11",
            "end_date": "2027-05-15",
            "teaching_days_per_week": 5,
            "exam_prep_days": 5,
            "excluded_days": 5,
            "buffer_slots": 4,
        },
        format="json",
    )
    assert cal_res.status_code == 200
    copy_res = head.post(
        "/api/v1/term-calendars/copy/",
        {
            "university_id": str(world.uni_a.pk),
            "source_batch_id": b3_id,
            "source_semester_number": 4,
            "target_batch_id": b4_id,
            "target_semester_number": 2,
        },
        format="json",
    )
    assert copy_res.status_code == 200
    assert str(copy_res.data["batch"]["id"]) == b4_id
    assert copy_res.data["semester_number"] == 2

    # #34 Parallel rollouts for the SAME course & university across Batch 3 Sem 4 and Batch 4 Sem 2
    b3 = Batch.objects.get(pk=b3_id)
    b4 = Batch.objects.get(pk=b4_id)
    r_b3 = rollout_ops.raise_for_approval(
        world.actor(world.csi),
        course=world.course,
        universities=[world.uni_a],
        batch=b3,
        semester_number=4,
    )[0]
    r_b4 = rollout_ops.raise_for_approval(
        world.actor(world.csi),
        course=world.course,
        universities=[world.uni_a],
        batch=b4,
        semester_number=2,
    )[0]
    assert r_b3.pk != r_b4.pk
    # Duplicate check for same (uni, batch, sem, course)
    with pytest.raises(DomainError) as dup:
        rollout_ops.raise_for_approval(
            world.actor(world.csi),
            course=world.course,
            universities=[world.uni_a],
            batch=b3,
            semester_number=4,
        )
    assert "already" in str(dup.value).lower()

    # #43 University sees formatted batch + semester + dates label
    detail = world.client(world.univ_a).get(f"/api/v1/rollouts/{r_b3.pk}/").data
    assert "Batch 3 (2025 intake) · Sem 4" in detail["semester_label"]

    # #39 & #40 Dashboard batch_current & batch_next
    dash = head.get("/api/v1/dashboard/").data
    assert len(dash["batch_current"]) == 2
    assert len(dash["batch_next"]) == 2
    b3_next = next(item for item in dash["batch_next"] if str(item["batch_id"]) == b3_id)
    assert b3_next["semester_number"] == 5
    assert len(b3_next["not_raised"]) >= 1

    # #41 Take r_b3 to LIVE, close Batch 3 Sem 4 -> r_b3 becomes COMPLETED & read-only, Batch 3 moves to Sem 5
    world.act(r_b3, world.univ_a, "approve")
    world.act(r_b3, world.csi, "hand_over_to_content", content_team=world.team)
    world.act(
        r_b3, world.content, "submit_prod_sequence",
        prod_sequence_url="https://docs.google.com/spreadsheets/d/test",
        estimated_slots_required=20,
    )
    world.act(r_b3, world.csi, "hand_over_to_program_ops")
    world.act(r_b3, world.program_ops, "mark_loaded_in_teachos", teachos_reference="TOS-B3-4")
    close_res = head.post(f"/api/v1/batches/{b3_id}/close-semester/")
    assert close_res.status_code == 200
    assert close_res.data["batch"]["current_semester_number"] == 5
    assert close_res.data["completed_rollouts"] == 1
    r_b3.refresh_from_db()
    assert r_b3.status == RolloutStatus.COMPLETED
    assert r_b3.completed_at is not None

    # Completed rollout is read-only
    ro_res = world.client(world.csi).post(
        f"/api/v1/rollouts/{r_b3.pk}/transition/",
        {"action": "hand_over_to_content"},
        format="json",
    )
    assert ro_res.status_code == 400
    assert ro_res.data["code"] == "rollout_completed"

    # #37 Map legacy unmapped rollout to batch + semester
    legacy = rollout_ops.raise_for_approval(
        world.actor(world.csi),
        course=world.course,
        universities=[world.uni_b],
        term=world.term,
    )[0]
    unmapped = world.client(world.platform).get("/api/v1/platform/rollouts/unmapped/").data
    assert any(row["id"] == str(legacy.pk) for row in unmapped)
    map_res = world.client(world.platform).post(
        f"/api/v1/platform/rollouts/{legacy.pk}/map-batch/",
        {"batch_id": b3_id, "semester_number": 5},
        format="json",
    )
    assert map_res.status_code == 200
    assert str(map_res.data["batch"]["id"]) == b3_id
    assert map_res.data["semester_number"] == 5
