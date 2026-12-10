from datetime import date, timedelta

from django.core.management import call_command
from django.utils import timezone
from freezegun import freeze_time

from adaptation.interactors import change_requests as cr_ops
from adaptation.models import ChangeRequest, CourseRollout, Term


def _shift(cr, **fields):
    ChangeRequest.objects.filter(pk=cr.pk).update(**fields)


def test_dashboard_summarises_requests_and_rollouts(world):
    rollout = world.share()
    world.share(world.uni_b)
    on_track = world.change_request(rollout)
    overdue = world.change_request(rollout)
    at_risk = world.change_request(rollout)
    waiting = world.send_for_review(world.change_request(rollout))
    now = timezone.now()
    _shift(overdue, sla_due_at=now - timedelta(hours=1))
    _shift(at_risk, sla_due_at=now + timedelta(hours=2))

    data = world.client(world.leader).get("/api/v1/dashboard/").data

    assert data["open_requests"] == 4
    assert data["waiting_on_university"] == 1
    assert data["rollouts_by_status"] == {"in_review": 1, "shared": 1}
    assert data["sla_summary"] == {"on_track": 1, "at_risk": 1, "breached": 1, "paused": 1,
                                   "met": 0}
    assert [row["reference_code"] for row in data["needs_attention"]] == [
        overdue.reference_code, at_risk.reference_code,
    ]
    assert data["open_by_university"] == [
        {"university_code": "UA", "total": 4, "by_status": {"open": 3, "sent_for_review": 1}},
    ]
    assert data["heatmap"]["cells"][0]["version_label"] == "v1"
    assert on_track.reference_code not in {r["reference_code"] for r in data["needs_attention"]}
    assert waiting.reference_code not in {r["reference_code"] for r in data["needs_attention"]}


def test_sla_compliance_counts_resolved_requests(world):
    rollout = world.share()
    met = world.change_request(rollout)
    late = world.change_request(rollout)
    for change_request in (met, late):
        change_request = world.send_for_review(change_request)
        cr_ops.transition_change_request(world.actor(world.univ_a), change_request,
                                         action="accept")
    _shift(late, sla_due_at=timezone.now() - timedelta(days=3))

    data = world.client(world.csi).get("/api/v1/dashboard/").data
    assert data["sla_compliance"] == {"resolved": 2, "met": 1, "breached": 1,
                                      "compliance_pct": 50.0}


@freeze_time("2026-09-02 12:00")
def test_weekly_trend_buckets_by_week(world):
    rollout = world.share()
    accepted = world.send_for_review(world.change_request(rollout))
    cr_ops.transition_change_request(world.actor(world.univ_a), accepted, action="accept")
    older = world.change_request(rollout)
    ancient = world.change_request(rollout)
    now = timezone.now()
    _shift(older, created_at=now - timedelta(days=8))
    _shift(ancient, created_at=now - timedelta(weeks=20))

    trend = world.client(world.leader).get("/api/v1/dashboard/").data["weekly_trend"]

    assert len(trend) == 12
    assert trend[0]["week_start"] == date(2026, 6, 15)
    assert trend[-1] == {"week_start": date(2026, 8, 31), "created": 1, "resolved": 1,
                         "breached": 0, "compliance_pct": 100.0}
    assert trend[-2]["created"] == 1
    assert sum(week["created"] for week in trend) == 2


@freeze_time("2026-09-01")
def test_heatmap_defaults_to_the_running_term(world):
    upcoming = Term.objects.create(program=world.program, code="T2", name="Term 2",
                                   start_date=date(2027, 1, 5), end_date=date(2027, 5, 30))
    world.share()
    client = world.client(world.csi)
    assert client.get("/api/v1/dashboard/").data["heatmap"]["term"]["code"] == "T1"
    explicit = client.get(f"/api/v1/dashboard/?term={upcoming.pk}").data["heatmap"]
    assert explicit["term"]["code"] == "T2"
    assert explicit["cells"] == []


def test_seed_command_covers_every_rollout_status(db):
    call_command("seed_demo_data")
    assert set(CourseRollout.objects.values_list("status", flat=True)) == {
        "pending_approval", "sent_back", "shared", "in_review", "approved", "live",
    }
    assert set(ChangeRequest.objects.values_list("status", flat=True)) == {
        "open", "pending_approval", "sent_for_review", "resolved", "rejection_pending",
        "rejected",
    }
