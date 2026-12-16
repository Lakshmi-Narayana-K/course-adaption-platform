from datetime import date, datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from freezegun import freeze_time

from adaptation.constants.enums import Role
from adaptation.models import CourseRollout, Term


def _due_in(rollout, hours):
    CourseRollout.objects.filter(pk=rollout.pk).update(
        edits_due_at=timezone.now() + timedelta(hours=hours))


def _request_edits(world, rollout):
    reviewer = get_user_model().objects.get(profile__university_id=rollout.university_id,
                                            profile__role=Role.UNIVERSITY_ADMIN)
    return world.act(rollout, reviewer, "request_edits", "Please adjust")


def test_dashboard_summarises_rollouts_and_open_edit_requests(world):
    world.raise_rollout(world.uni_c)
    on_track = _request_edits(world, world.send(world.uni_a))
    breached = _request_edits(world, world.send(world.uni_b))
    _due_in(breached, -1)

    data = world.client(world.platform).get("/api/v1/dashboard/").data

    assert data["rollouts_by_status"] == {"awaiting_csi_head": 1,
                                          "university_edits_requested": 2}
    assert data["waiting_on"] == {"csi_head": 1, "csi_team": 2}
    assert data["open_edit_requests"] == 2
    assert data["edit_sla"] == {"on_track": 1, "at_risk": 0, "breached": 1}
    assert [row["rollout_id"] for row in data["needs_attention"]] == [breached.pk]
    assert on_track.pk not in {row["rollout_id"] for row in data["needs_attention"]}
    assert data["by_university"][0] == {
        "university_code": "UA", "total": 1, "by_status": {"university_edits_requested": 1},
    }
    cells = {cell["university_code"]: cell for cell in data["heatmap"]["cells"]}
    assert cells["UA"]["edit_rounds"] == 1
    assert cells["UC"]["edit_rounds"] == 0


def test_edit_sla_compliance_counts_returned_revisions(world):
    met = _request_edits(world, world.send(world.uni_a))
    late = _request_edits(world, world.send(world.uni_b))
    _due_in(late, -72)
    for rollout in (met, late):
        world.version(rollout)
        world.act(rollout, world.csi, "send_to_university")

    data = world.client(world.csi).get("/api/v1/dashboard/").data
    assert data["edit_sla_compliance"] == {"completed": 2, "met": 1, "breached": 1,
                                           "compliance_pct": 50.0}
    assert data["open_edit_requests"] == 0


def test_weekly_trend_buckets_by_week(world):
    now = datetime(2026, 9, 2, 12, 0)
    with freeze_time(now - timedelta(days=8)):
        older = _request_edits(world, world.send(world.uni_b))
    with freeze_time(now - timedelta(weeks=20)):
        uni_d = world._university("UD", portal=True)
        uni_d.default_coordinator = world.csi
        uni_d.save(update_fields=["default_coordinator"])
        world._user("univ_d", Role.UNIVERSITY_ADMIN, university=uni_d)
        _request_edits(world, world.send(uni_d))
    with freeze_time(now):
        returned = _request_edits(world, world.send(world.uni_a))
        world.version(returned)
        world.act(returned, world.csi, "send_to_university")
        trend = world.client(world.platform).get("/api/v1/dashboard/").data["weekly_trend"]

    assert older.edits_due_at is not None
    assert len(trend) == 12
    assert trend[0]["week_start"] == date(2026, 6, 15)
    assert trend[-1] == {"week_start": date(2026, 8, 31), "requested": 1, "returned": 1,
                         "breached": 0, "compliance_pct": 100.0}
    assert trend[-2]["requested"] == 1
    assert sum(week["requested"] for week in trend) == 2


@freeze_time("2026-09-01")
def test_heatmap_defaults_to_the_running_term(world):
    upcoming = Term.objects.create(program=world.program, code="T2", name="Term 2",
                                   start_date=date(2027, 1, 5), end_date=date(2027, 5, 30))
    world.raise_rollout()
    client = world.client(world.csi)
    assert client.get("/api/v1/dashboard/").data["heatmap"]["term"]["code"] == "T1"
    explicit = client.get(f"/api/v1/dashboard/?term={upcoming.pk}").data["heatmap"]
    assert explicit["term"]["code"] == "T2"
    assert explicit["cells"] == []


def test_seed_command_covers_every_rollout_status(db):
    call_command("seed_demo_data")
    assert set(CourseRollout.objects.values_list("status", flat=True)) == {
        "adaptation_requested", "preparing_for_university", "awaiting_csi_head",
        "csi_head_changes_requested", "awaiting_university_review", "university_edits_requested",
        "approved_by_university", "with_content_team", "csi_sequence_review",
        "with_program_ops", "live",
    }
