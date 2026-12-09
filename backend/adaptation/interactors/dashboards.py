"""Read-only aggregations for the shared CSI / Leadership dashboard."""

from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import timezone

from adaptation.constants.enums import (
    TERMINAL_REQUEST_STATUSES,
    ChangeRequestStatus,
    SlaStatus,
)
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.interactors.common import sla_snapshot
from adaptation.storages import scoped_queries

WEEKLY_TREND_WEEKS = 12
ATTENTION_STATUSES = (SlaStatus.BREACHED, SlaStatus.AT_RISK)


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


def _sla_compliance(change_requests, now) -> dict:
    finished = [cr for cr in change_requests if cr.status == ChangeRequestStatus.RESOLVED]
    met = sum(1 for cr in finished if sla_snapshot(cr, now).status == SlaStatus.MET)
    return {
        "resolved": len(finished),
        "met": met,
        "breached": len(finished) - met,
        "compliance_pct": round(100 * met / len(finished), 1) if finished else None,
    }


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
    terms = scoped_queries.terms(actor)
    if term_id:
        term = terms.filter(pk=term_id).first()
    else:
        started = terms.filter(start_date__lte=timezone.localdate()).order_by("-start_date")
        term = started.first() or terms.first()
    if term is None:
        return {"term": None, "universities": [], "courses": [], "cells": []}
    rollouts = list(scoped_queries.rollouts(actor).filter(term=term))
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
                "version_label": r.current_version.label,
            }
            for r in rollouts
        ],
    }


def dashboard(actor: Actor, *, term_id=None) -> dict:
    policy.require(actor, Permission.VIEW_DASHBOARD)
    now = timezone.now()
    all_requests = list(scoped_queries.change_requests(actor))
    open_requests = [cr for cr in all_requests if cr.status not in TERMINAL_REQUEST_STATUSES]
    snapshots = {cr.pk: sla_snapshot(cr, now) for cr in open_requests}

    by_university: dict[str, Counter] = defaultdict(Counter)
    for cr in open_requests:
        by_university[cr.university.code][cr.status] += 1
    attention = sorted(
        (cr for cr in open_requests if snapshots[cr.pk].status in ATTENTION_STATUSES),
        key=lambda cr: snapshots[cr.pk].effective_due_at,
    )
    return {
        "open_requests": len(open_requests),
        "waiting_on_university": sum(
            1 for cr in open_requests if cr.status == ChangeRequestStatus.SENT_FOR_REVIEW
        ),
        "rollouts_by_status": dict(
            Counter(scoped_queries.rollouts(actor).values_list("status", flat=True))
        ),
        "sla_summary": _sla_summary(snapshots.values()),
        "sla_compliance": _sla_compliance(all_requests, now),
        "needs_attention": [_request_row(cr, snapshots[cr.pk]) for cr in attention],
        "open_by_university": [
            {"university_code": code, "total": sum(counter.values()), "by_status": dict(counter)}
            for code, counter in sorted(by_university.items())
        ],
        "weekly_trend": _weekly_trend(all_requests, now),
        "heatmap": _term_heatmap(actor, term_id),
    }
