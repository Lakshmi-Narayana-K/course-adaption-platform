from datetime import date, timedelta
from unittest import mock

from django.core import mail
from django.utils import timezone
from freezegun import freeze_time

from adaptation.constants.enums import NotificationStatus, Visibility
from adaptation.interactors import change_requests as cr_ops
from adaptation.interactors import courses as course_ops
from adaptation.interactors.communications import post_communication
from adaptation.models import ChangeRequest, NotificationLog, Term


def _shift(cr, **fields):
    ChangeRequest.objects.filter(pk=cr.pk).update(**fields)


# ---------------------------------------------------------------- dashboards


def test_csi_dashboard_buckets(world):
    rollout = world.share()
    on_track = world.change_request(rollout)
    overdue = world.change_request(rollout)
    at_risk = world.change_request(rollout)
    now = timezone.now()
    _shift(overdue, sla_due_at=now - timedelta(hours=1))
    _shift(at_risk, sla_due_at=now + timedelta(hours=2))

    data = world.client(world.csi).get("/api/v1/dashboards/csi/").data
    assert {row["reference_code"] for row in data["my_open_items"]} == {
        on_track.reference_code, overdue.reference_code, at_risk.reference_code
    }
    assert [row["reference_code"] for row in data["overdue"]] == [overdue.reference_code]
    assert [row["reference_code"] for row in data["at_risk"]] == [at_risk.reference_code]
    assert data["sla_summary"] == {"on_track": 1, "at_risk": 1, "breached": 1, "paused": 0,
                                   "met": 0}
    assert data["open_by_university"][0]["total"] == 3
    assert len(data["pending_triage"]) == 3


def test_content_dashboard_groups_queue_by_course(world):
    cr = world.change_request(world.share())
    cr = cr_ops.transition_change_request(world.actor(world.csi), cr, action="route_to_content")
    cr_ops.update_change_request(world.actor(world.csi), cr, {"assigned_content": world.content})
    data = world.client(world.content).get("/api/v1/dashboards/content/").data
    assert data["queue_by_course"][0]["course_code"] == "PY101"
    assert data["queue_by_course"][0]["count"] == 1
    assert [row["reference_code"] for row in data["assigned_to_me"]] == [cr.reference_code]


def _resolve(world, cr, label):
    csi = world.actor(world.csi)
    content = world.actor(world.content)
    cr = cr_ops.transition_change_request(csi, cr, action="route_to_content")
    course_ops.create_adapted_version(content, cr.rollout, version_label=label,
                                      artifact_url="https://example.com/a",
                                      is_deviation_from_base=True, deviation_summary="Extra",
                                      resolves_change_requests=[cr])
    cr.refresh_from_db()
    cr = cr_ops.transition_change_request(content, cr, action="mark_version_ready")
    cr = cr_ops.transition_change_request(csi, cr, action="send_to_university")
    return cr_ops.transition_change_request(csi, cr, action="resolve")


def test_leadership_dashboard_metrics(world):
    rollout = world.share()
    met = _resolve(world, world.change_request(rollout), "v1.1")
    late = _resolve(world, world.change_request(rollout), "v1.2")
    now = timezone.now()
    _shift(met, created_at=now - timedelta(hours=10))
    _shift(late, created_at=now - timedelta(days=5), sla_due_at=now - timedelta(days=3))
    stuck = world.change_request(rollout)
    _shift(stuck, updated_at=now - timedelta(days=9))
    held = world.change_request(rollout)
    cr_ops.transition_change_request(world.actor(world.csi), held, action="hold", reason="Wait")
    _shift(held, updated_at=now - timedelta(days=9))

    data = world.client(world.leader).get("/api/v1/dashboards/leadership/?stuck_days=5").data
    assert data["sla_compliance"] == {"resolved": 2, "met": 1, "breached": 1,
                                      "compliance_pct": 50.0}
    turnaround = data["avg_turnaround_by_university"][0]
    assert turnaround["university_code"] == "UA"
    assert turnaround["resolved_count"] == 2
    assert turnaround["avg_turnaround_hours"] > 10
    assert [row["reference_code"] for row in data["stuck_requests"]] == [stuck.reference_code]
    assert data["pending_by_status"] == {"logged": 1, "on_hold": 1}
    heatmap = data["heatmap"]
    assert heatmap["term"]["code"] == "T1"
    assert heatmap["cells"][0]["open_requests"] == 2
    assert heatmap["cells"][0]["is_deviation"] is True
    assert {row["version_label"] for row in data["deviations"]} == {"v1.1", "v1.2"}


@freeze_time("2026-09-02 12:00")
def test_leadership_weekly_trend_buckets_by_week(world):
    rollout = world.share()
    _resolve(world, world.change_request(rollout), "v1.1")
    late = _resolve(world, world.change_request(rollout), "v1.2")
    world.change_request(rollout)
    ancient = world.change_request(rollout)
    now = timezone.now()
    _shift(late, created_at=now - timedelta(days=8), sla_due_at=now - timedelta(days=3))
    _shift(ancient, created_at=now - timedelta(weeks=20))

    trend = world.client(world.leader).get("/api/v1/dashboards/leadership/").data["weekly_trend"]

    assert len(trend) == 12
    assert trend[0]["week_start"] == date(2026, 6, 15)
    assert trend[-1] == {"week_start": date(2026, 8, 31), "created": 2, "resolved": 2,
                         "breached": 1, "compliance_pct": 50.0}
    assert trend[-2]["created"] == 1
    assert trend[-2]["compliance_pct"] is None
    assert sum(week["created"] for week in trend) == 3


@freeze_time("2026-09-01")
def test_heatmap_defaults_to_the_running_term(world):
    upcoming = Term.objects.create(program=world.program, code="T2", name="Term 2",
                                   start_date=date(2027, 1, 5), end_date=date(2027, 5, 30))
    world.share()
    client = world.client(world.leader)

    assert client.get("/api/v1/dashboards/leadership/").data["heatmap"]["term"]["code"] == "T1"
    explicit = client.get(f"/api/v1/dashboards/leadership/?term={upcoming.pk}").data["heatmap"]
    assert explicit["term"]["code"] == "T2"
    assert explicit["cells"] == []


def test_dashboards_are_role_gated(world):
    assert world.client(world.univ_a).get("/api/v1/dashboards/leadership/").status_code == 403
    assert world.client(world.content).get("/api/v1/dashboards/csi/").status_code == 403
    assert world.client(world.leader).get(
        "/api/v1/dashboards/leadership/?stuck_days=abc").status_code == 400


# ---------------------------------------------------------------- notifications


def test_request_creation_emails_internal_recipients(world, settings,
                                                     django_capture_on_commit_callbacks):
    settings.EMAIL_NOTIFICATIONS_ENABLED = True
    rollout = world.share()
    with django_capture_on_commit_callbacks(execute=True):
        world.change_request(rollout, user=world.univ_a)
    recipients = {address for message in mail.outbox for address in message.to}
    assert "csi@example.com" in recipients
    assert all(message.subject.startswith("[Course Adaptation]") for message in mail.outbox)
    assert NotificationLog.objects.filter(event_type="change_request_created",
                                          status=NotificationStatus.SENT).exists()


def test_actor_is_not_notified_about_own_action(world, settings,
                                                django_capture_on_commit_callbacks):
    settings.EMAIL_NOTIFICATIONS_ENABLED = True
    rollout = world.share()
    with django_capture_on_commit_callbacks(execute=True):
        world.change_request(rollout)
    assert not NotificationLog.objects.filter(event_type="change_request_created",
                                              recipient_email="csi@example.com").exists()


def test_external_message_notifies_portal_users_only_when_enabled(
    world, settings, django_capture_on_commit_callbacks
):
    settings.EMAIL_NOTIFICATIONS_ENABLED = True
    cr_a = world.change_request(world.share(world.uni_a))
    cr_c = world.change_request(world.share(world.uni_c))
    csi = world.actor(world.csi)
    with django_capture_on_commit_callbacks(execute=True):
        post_communication(csi, change_request=cr_a, body="hello",
                           visibility=Visibility.EXTERNAL)
        post_communication(csi, change_request=cr_c, body="hello",
                           visibility=Visibility.EXTERNAL)
    logs = NotificationLog.objects.filter(event_type="communication_posted")
    emails = set(logs.values_list("recipient_email", flat=True))
    assert "univ_a@example.com" in emails
    assert "univ_c@example.com" not in emails


def test_internal_message_never_emails_university(world, settings,
                                                  django_capture_on_commit_callbacks):
    settings.EMAIL_NOTIFICATIONS_ENABLED = True
    cr = world.change_request(world.share())
    with django_capture_on_commit_callbacks(execute=True):
        post_communication(world.actor(world.content), change_request=cr, body="internal")
    assert not NotificationLog.objects.filter(recipient_email="univ_a@example.com").exists()


def test_notifications_skipped_when_disabled(world, settings,
                                             django_capture_on_commit_callbacks):
    settings.EMAIL_NOTIFICATIONS_ENABLED = False
    with django_capture_on_commit_callbacks(execute=True):
        world.change_request(world.share(), user=world.univ_a)
    assert mail.outbox == []
    assert set(NotificationLog.objects.values_list("status", flat=True)) == {
        NotificationStatus.SKIPPED
    }


def test_delivery_failure_is_logged_and_does_not_break_workflow(
    world, settings, django_capture_on_commit_callbacks
):
    settings.EMAIL_NOTIFICATIONS_ENABLED = True
    with (
        mock.patch("adaptation.notifications.adapters.send_mail",
                   side_effect=ConnectionError("smtp down")),
        django_capture_on_commit_callbacks(execute=True),
    ):
        cr = world.change_request(world.share(), user=world.univ_a)
    assert ChangeRequest.objects.filter(pk=cr.pk).exists()
    failed = NotificationLog.objects.filter(status=NotificationStatus.FAILED)
    assert failed.exists()
    assert "smtp down" in failed.first().error_message


def test_notification_log_endpoint_is_csi_and_leadership_only(world):
    assert world.client(world.csi).get("/api/v1/notifications/").status_code == 200
    assert world.client(world.content).get("/api/v1/notifications/").status_code == 403
