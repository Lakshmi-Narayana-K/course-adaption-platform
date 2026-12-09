"""Read-only aggregations for the CSI, Content and Leadership dashboards."""

from collections import Counter, defaultdict
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from adaptation.constants.enums import (
    TERMINAL_REQUEST_STATUSES,
    ChangeRequestStatus,
    RolloutStatus,
    SlaStatus,
)
from adaptation.domain.access_policy import Actor
from adaptation.domain.sla import active_turnaround_seconds
from adaptation.interactors.common import sla_snapshot
from adaptation.storages import scoped_queries

SECONDS_PER_HOUR = 3600
WEEKLY_TREND_WEEKS = 12


def _request_row(change_request, snapshot) -> dict:
    return {
        "id": change_request.pk,
        "reference_code": change_request.reference_code,
        "university_code": change_request.university.code,
        "course_code": change_request.course.code,
        "term_code": change_request.term.code,
        "request_type": change_request.request_type,
        "status": change_request.status,
        "priority": change_request.priority,
        "owner_name": (change_request.owner.get_full_name() or change_request.owner.username)
        if change_request.owner else "",
        "sla_status": snapshot.status,
        "sla_due_at": snapshot.effective_due_at,
        "updated_at": change_request.updated_at,
    }


def _sla_summary(snapshots) -> dict:
    counts = Counter(snapshot.status for snapshot in snapshots)
    return {status.value: counts.get(status.value, 0) for status in SlaStatus}


def csi_dashboard(actor: Actor) -> dict:
    now = timezone.now()
    open_requests = list(
        scoped_queries.change_requests(actor).exclude(status__in=TERMINAL_REQUEST_STATUSES)
    )
    snapshots = {cr.pk: sla_snapshot(cr, now) for cr in open_requests}
    mine = [cr for cr in open_requests if cr.owner_id == actor.user.pk]

    by_university: dict[str, Counter] = defaultdict(Counter)
    for cr in open_requests:
        by_university[cr.university.code][cr.status] += 1

    rollouts = scoped_queries.rollouts(actor)
    return {
        "my_open_items": [_request_row(cr, snapshots[cr.pk]) for cr in mine],
        "pending_triage": [
            _request_row(cr, snapshots[cr.pk])
            for cr in open_requests if cr.status == ChangeRequestStatus.LOGGED
        ],
        "overdue": [
            _request_row(cr, snapshots[cr.pk])
            for cr in open_requests if snapshots[cr.pk].status == SlaStatus.BREACHED
        ],
        "at_risk": [
            _request_row(cr, snapshots[cr.pk])
            for cr in open_requests if snapshots[cr.pk].status == SlaStatus.AT_RISK
        ],
        "sla_summary": _sla_summary(snapshots.values()),
        "open_by_university": [
            {"university_code": code, "total": sum(counter.values()), "by_status": dict(counter)}
            for code, counter in sorted(by_university.items())
        ],
        "rollouts_by_status": dict(Counter(rollouts.values_list("status", flat=True))),
        "awaiting_validation": rollouts.filter(
            status=RolloutStatus.INSTRUCTOR_VALIDATION
        ).count(),
        "in_conflict_review": rollouts.filter(status=RolloutStatus.CONFLICT_REVIEW).count(),
    }


def content_dashboard(actor: Actor) -> dict:
    now = timezone.now()
    queue = scoped_queries.change_requests(actor).filter(
        status=ChangeRequestStatus.WITH_CONTENT
    ).order_by("course__code", "sla_due_at")
    grouped: dict[str, list] = defaultdict(list)
    for cr in queue:
        grouped[cr.course.code].append(_request_row(cr, sla_snapshot(cr, now)))
    return {
        "queue_by_course": [
            {"course_code": code, "count": len(rows), "requests": rows}
            for code, rows in grouped.items()
        ],
        "assigned_to_me": [
            _request_row(cr, sla_snapshot(cr, now))
            for cr in queue if cr.assigned_content_id == actor.user.pk
        ],
        "ready_for_csi": scoped_queries.change_requests(actor).filter(
            status=ChangeRequestStatus.UPDATED_VERSION_READY
        ).count(),
    }


def _sla_compliance(change_requests, now) -> dict:
    finished = [cr for cr in change_requests if cr.status == ChangeRequestStatus.RESOLVED]
    met = sum(1 for cr in finished if sla_snapshot(cr, now).status == SlaStatus.MET)
    return {
        "resolved": len(finished),
        "met": met,
        "breached": len(finished) - met,
        "compliance_pct": round(100 * met / len(finished), 1) if finished else None,
    }


def _average_turnaround(change_requests) -> list[dict]:
    durations: dict[str, list[int]] = defaultdict(list)
    for cr in change_requests:
        if cr.status != ChangeRequestStatus.RESOLVED:
            continue
        durations[cr.university.code].append(
            active_turnaround_seconds(
                created_at=cr.created_at,
                completed_at=cr.status_changed_at,
                paused_total_sec=cr.sla_paused_total_sec,
            )
        )
    return [
        {
            "university_code": code,
            "resolved_count": len(values),
            "avg_turnaround_hours": round(sum(values) / len(values) / SECONDS_PER_HOUR, 1),
        }
        for code, values in sorted(durations.items())
    ]


def _weekly_trend(change_requests, now) -> list[dict]:
    """Requests created and resolved per Monday-starting week, oldest first."""
    current_week = timezone.localdate(now)
    current_week -= timedelta(days=current_week.weekday())
    buckets = {
        current_week - timedelta(weeks=offset): {"created": 0, "resolved": 0, "met": 0}
        for offset in reversed(range(WEEKLY_TREND_WEEKS))
    }

    def week_of(moment):
        day = timezone.localdate(moment)
        return day - timedelta(days=day.weekday())

    for cr in change_requests:
        created = buckets.get(week_of(cr.created_at))
        if created:
            created["created"] += 1
        if cr.status != ChangeRequestStatus.RESOLVED:
            continue
        resolved = buckets.get(week_of(cr.status_changed_at))
        if resolved:
            resolved["resolved"] += 1
            resolved["met"] += sla_snapshot(cr, now).status == SlaStatus.MET
    return [
        {
            "week_start": week,
            "created": bucket["created"],
            "resolved": bucket["resolved"],
            "breached": bucket["resolved"] - bucket["met"],
            "compliance_pct": round(100 * bucket["met"] / bucket["resolved"], 1)
            if bucket["resolved"] else None,
        }
        for week, bucket in buckets.items()
    ]


def _term_heatmap(actor: Actor, term_id) -> dict:
    rollouts = scoped_queries.rollouts(actor)
    terms = scoped_queries.terms(actor)
    if term_id:
        term = terms.filter(pk=term_id).first()
    else:
        started = terms.filter(start_date__lte=timezone.localdate()).order_by("-start_date")
        term = started.first() or terms.first()
    if term is None:
        return {"term": None, "universities": [], "courses": [], "cells": []}
    rollouts = list(rollouts.filter(term=term))
    open_counts = Counter(
        scoped_queries.change_requests(actor)
        .filter(term=term)
        .exclude(status__in=TERMINAL_REQUEST_STATUSES)
        .values_list("rollout_id", flat=True)
    )
    universities = sorted({(r.university.code, r.university.name) for r in rollouts})
    courses = sorted({(r.course.code, r.course.title) for r in rollouts})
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
                "open_requests": open_counts.get(r.pk, 0),
                "is_deviation": r.active_version.is_deviation_from_base,
            }
            for r in rollouts
        ],
    }


def leadership_dashboard(actor: Actor, *, term_id=None, stuck_days: int | None = None) -> dict:
    now = timezone.now()
    stuck_days = stuck_days or settings.STUCK_REQUEST_DEFAULT_DAYS
    all_requests = list(scoped_queries.change_requests(actor))
    open_requests = [cr for cr in all_requests if cr.status not in TERMINAL_REQUEST_STATUSES]
    stuck_cutoff = now - timedelta(days=stuck_days)
    stuck = [
        cr for cr in open_requests
        if cr.updated_at < stuck_cutoff and cr.status != ChangeRequestStatus.ON_HOLD
    ]
    deviations = scoped_queries.course_versions(actor).filter(is_deviation_from_base=True)
    return {
        "pending_by_status": dict(Counter(cr.status for cr in open_requests)),
        "sla_summary": _sla_summary(sla_snapshot(cr, now) for cr in open_requests),
        "sla_compliance": _sla_compliance(all_requests, now),
        "avg_turnaround_by_university": _average_turnaround(all_requests),
        "weekly_trend": _weekly_trend(all_requests, now),
        "stuck_days": stuck_days,
        "stuck_requests": [_request_row(cr, sla_snapshot(cr, now)) for cr in stuck],
        "heatmap": _term_heatmap(actor, term_id),
        "deviations": [
            {
                "version_id": version.pk,
                "course_code": version.course.code,
                "university_code": version.university.code,
                "term_code": version.term.code,
                "version_label": version.version_label,
                "deviation_summary": version.deviation_summary,
            }
            for version in deviations
        ],
    }
