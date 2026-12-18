from datetime import date

from adaptation.constants.enums import SlotFeasibilityStatus


def test_resource_links_and_university_masking(world):
    csi = world.client(world.csi)
    univ = world.client(world.univ_a)
    content = world.client(world.content)

    rollout = world.send()
    # Approve with an optional BoS / email approval reference URL
    approved = univ.post(f"/api/v1/rollouts/{rollout.pk}/transition/", {
        "action": "approve",
        "reason": "Approved in BoS meeting",
        "approval_reference_url": "https://drive.google.com/file/d/bos-minutes-a/view",
    }, format="json")
    assert approved.status_code == 200
    assert approved.data["approval_reference_url"] == (
        "https://drive.google.com/file/d/bos-minutes-a/view"
    )

    world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)

    # Content team attaches learning.ccbp URL + Prod Sequence URL on submission
    submitted = content.post(f"/api/v1/rollouts/{rollout.pk}/transition/", {
        "action": "submit_prod_sequence",
        "learning_portal_url": "https://learning.ccbp.in/course/py101-ua",
        "prod_sequence_url": "https://docs.google.com/spreadsheets/d/py101-ua-seq",
        "estimated_slots_required": 36,
    }, format="json")
    assert submitted.status_code == 200
    assert submitted.data["learning_portal_url"] == "https://learning.ccbp.in/course/py101-ua"

    # University sees its own approval reference URL, NEVER internal learning.ccbp or slot_summary
    univ_detail = univ.get(f"/api/v1/rollouts/{rollout.pk}/").data
    assert univ_detail["approval_reference_url"] == (
        "https://drive.google.com/file/d/bos-minutes-a/view"
    )
    assert univ_detail["learning_portal_url"] is None
    assert univ_detail["slot_summary"] is None

    # List endpoint also hides learning_portal_url & slot_summary from university
    univ_list = univ.get("/api/v1/rollouts/").data
    assert len(univ_list) == 1
    assert univ_list[0]["learning_portal_url"] is None
    assert univ_list[0]["slot_summary"] is None

    # CSI sees full resource links + slot_summary in list endpoint
    csi_list = csi.get("/api/v1/rollouts/").data
    assert csi_list[0]["learning_portal_url"] == "https://learning.ccbp.in/course/py101-ua"
    assert csi_list[0]["slot_summary"]["status"] == SlotFeasibilityStatus.UNCONFIGURED


def test_rollouts_list_filters_by_content_team_and_slot_status(world):
    csi = world.client(world.csi)
    csi.patch(f"/api/v1/courses/{world.course.pk}/", {
        "code": world.course.code,
        "title": world.course.title,
        "credits": 3.5,
        "lecture_classes_per_week": 2,
        "tutorial_classes_per_week": 1,
        "practice_classes_per_week": 1,
    }, format="json")
    csi.put("/api/v1/term-calendars/", {
        "university_id": str(world.uni_a.pk),
        "term_id": str(world.term.pk),
        "start_date": str(date(2026, 7, 6)),
        "end_date": str(date(2026, 9, 25)),
        "teaching_days_per_week": 5,
        "exam_prep_days": 5,
        "excluded_days": 5,
        "buffer_slots": 4,
    }, format="json")

    rollout = world.send()
    world.act(rollout, world.univ_a, "approve")
    world.act(rollout, world.csi, "hand_over_to_content", content_team=world.team)
    csi.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "estimated_slots_required": 48,  # exceeds 40 base + 4 buffer = 44 -> overflow
    }, format="json")

    overflow = csi.get("/api/v1/rollouts/?slot_status=overflow").data
    assert [row["id"] for row in overflow] == [str(rollout.pk)]
    assert overflow[0]["slot_summary"]["status"] == SlotFeasibilityStatus.OVERFLOW
    assert overflow[0]["slot_summary"]["ltp_label"] == "2-1-1"

    assert csi.get("/api/v1/rollouts/?slot_status=fits").data == []
    by_team = csi.get(f"/api/v1/rollouts/?content_team={world.team.pk}").data
    assert [row["id"] for row in by_team] == [str(rollout.pk)]

    # Dashboard surfaces slot_feasibility counts, slot_attention, and delivery_pipeline
    dash = csi.get("/api/v1/dashboard/").data
    assert dash["slot_feasibility"]["overflow"] == 1
    assert len(dash["slot_attention"]) == 1
    assert dash["slot_attention"][0]["rollout_id"] == rollout.pk
    pipeline = {row["status"]: row["count"] for row in dash["delivery_pipeline"]}
    assert pipeline["with_content_team"] == 1
    assert pipeline["csi_sequence_review"] == 0
    assert pipeline["with_program_ops"] == 0


def test_global_audit_logs_filters_and_enrichment(world):
    csi = world.client(world.csi)
    univ = world.client(world.univ_a)
    content = world.client(world.content)
    program_ops = world.client(world.program_ops)
    rollout = world.send()
    world.act(rollout, world.univ_a, "approve")
    csi.patch(f"/api/v1/rollouts/{rollout.pk}/slot-planning/", {
        "estimated_slots_required": 35,
    }, format="json")

    logs = csi.get(f"/api/v1/audit-logs/?university={world.uni_a.pk}&limit=20").data
    assert len(logs) >= 2
    assert all(row["university_code"] == world.uni_a.code for row in logs)
    assert any(row["event_type"] == "slot_planning_updated" for row in logs)
    assert any(row["course_code"] == world.course.code for row in logs)

    by_event = csi.get("/api/v1/audit-logs/?event_type=status_changed:approve").data
    assert len(by_event) == 1
    assert by_event[0]["rollout"] == str(rollout.pk)

    # University never sees internal slot_planning on rollout-scoped activity
    univ_logs = univ.get(f"/api/v1/audit-logs/?rollout={rollout.pk}").data
    assert all(row["event_type"] != "slot_planning_updated" for row in univ_logs)

    assert content.get("/api/v1/audit-logs/?limit=10").status_code == 403
    assert program_ops.get("/api/v1/audit-logs/?limit=10").status_code == 403
    assert content.get(f"/api/v1/audit-logs/?rollout={rollout.pk}").status_code == 200
