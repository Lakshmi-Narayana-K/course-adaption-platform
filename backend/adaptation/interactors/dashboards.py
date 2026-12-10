"""Read-only aggregations for the shared CSI / Platform Admin dashboard."""

from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import timezone

from adaptation.constants.enums import WAITING_ON_BY_STATUS, SlaStatus
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.interactors.common import edit_sla_snapshot
from adaptation.storages import scoped_queries

WEEKLY_TREND_WEEKS = 12
ATTENTION_STATUSES = (SlaStatus.BREACHED, SlaStatus.AT_RISK)
EDIT_REQUESTED_EVENT = "status_changed:request_edits"


def _attention_row(rollout, snapshot) -> dict:
    coordinator = rollout.coordinator
    return {
        "rollout_id": rollout.pk,
        "university_code": rollout.university.code,
        "course_code": rollout.course.code,
        "term_code": rollout.term.code,
        "status": rollout.status,
        "coordinator_name": (coordinator.get_full_name() or coordinator.username)
        if coordinator else "",
        "sla_status": snapshot.status,
        "sla_due_at": snapshot.due_at,
    }


def _week_of(moment):
    day = timezone.localdate(moment)
    return day - timedelta(days=day.weekday())


def _edit_turnarounds(actor: Actor):
    """Audit events that closed an edit request (revision back with the university)."""
    return scoped_queries.audit_logs(actor).filter(after_data__has_key="edit_sla_met")


def _sla_compliance(closed) -> dict:
    met = sum(1 for log in closed if log.after_data["edit_sla_met"])
    return {
        "completed": len(closed),
        "met": met,
        "breached": len(closed) - met,
        "compliance_pct": round(100 * met / len(closed), 1) if closed else None,
    }


def _weekly_trend(actor: Actor, closed, now) -> list[dict]:
    """Edit requests raised and revisions returned per Monday-starting week, oldest first."""
    current_week = _week_of(now)
    buckets = {
        current_week - timedelta(weeks=offset): {"requested": 0, "returned": 0, "met": 0}
        for offset in reversed(range(WEEKLY_TREND_WEEKS))
    }
    for log in scoped_queries.audit_logs(actor).filter(event_type=EDIT_REQUESTED_EVENT):
        bucket = buckets.get(_week_of(log.created_at))
        if bucket:
            bucket["requested"] += 1
    for log in closed:
        bucket = buckets.get(_week_of(log.created_at))
        if bucket:
            bucket["returned"] += 1
            bucket["met"] += bool(log.after_data["edit_sla_met"])
    return [
        {
            "week_start": week,
            "requested": bucket["requested"],
            "returned": bucket["returned"],
            "breached": bucket["returned"] - bucket["met"],
            "compliance_pct": round(100 * bucket["met"] / bucket["returned"], 1)
            if bucket["returned"] else None,
        }
        for week, bucket in buckets.items()
    ]


def _term_heatmap(actor: Actor, rollouts, term_id) -> dict:
    terms = scoped_queries.terms(actor)
    if term_id:
        term = terms.filter(pk=term_id).first()
    else:
        started = terms.filter(start_date__lte=timezone.localdate()).order_by("-start_date")
        term = started.first() or terms.first()
    if term is None:
        return {"term": None, "universities": [], "courses": [], "cells": []}
    in_term = [rollout for rollout in rollouts if rollout.term_id == term.pk]
    edit_rounds = Counter(
        scoped_queries.audit_logs(actor)
        .filter(event_type=EDIT_REQUESTED_EVENT, rollout__term=term)
        .values_list("rollout_id", flat=True)
    )
    universities = sorted({(r.university.code, r.university.name) for r in in_term})
    courses = sorted({(r.course.code, r.course.title) for r in in_term})
    return {
        "term": {"id": term.pk, "code": term.code, "name": term.name},
        "universities": [{"code": code, "name": name} for code, name in universities],
        "courses": [{"code": code, "title": title} for code, title in courses],
        "cells": [
            {
                "rollout_id": r.pk,
                "university_code": r.university.code,
                "course_code": r.course.code,
                "status": r.status,
                "edit_rounds": edit_rounds.get(r.pk, 0),
                "version_label": r.current_version.label,
            }
            for r in in_term
        ],
    }


def dashboard(actor: Actor, *, term_id=None) -> dict:
    policy.require(actor, Permission.VIEW_DASHBOARD)
    now = timezone.now()
    rollouts = list(scoped_queries.rollouts(actor))
    snapshots = {r.pk: snap for r in rollouts if (snap := edit_sla_snapshot(r, now))}
    closed = list(_edit_turnarounds(actor))

    by_university: dict[str, Counter] = defaultdict(Counter)
    for rollout in rollouts:
        by_university[rollout.university.code][rollout.status] += 1
    attention = sorted(
        (r for r in rollouts if r.pk in snapshots and snapshots[r.pk].status in ATTENTION_STATUSES),
        key=lambda r: snapshots[r.pk].due_at,
    )
    edit_sla = Counter(snapshot.status for snapshot in snapshots.values())
    return {
        "rollouts_by_status": dict(Counter(r.status for r in rollouts)),
        "waiting_on": dict(Counter(WAITING_ON_BY_STATUS[r.status] for r in rollouts)),
        "open_edit_requests": len(snapshots),
        "edit_sla": {status: edit_sla.get(status, 0)
                     for status in (SlaStatus.ON_TRACK, SlaStatus.AT_RISK, SlaStatus.BREACHED)},
        "edit_sla_compliance": _sla_compliance(closed),
        "needs_attention": [_attention_row(r, snapshots[r.pk]) for r in attention],
        "by_university": [
            {"university_code": code, "total": sum(counter.values()), "by_status": dict(counter)}
            for code, counter in sorted(by_university.items())
        ],
        "weekly_trend": _weekly_trend(actor, closed, now),
        "heatmap": _term_heatmap(actor, rollouts, term_id),
    }
