"""Read-only aggregations for the shared CSI / Platform Admin dashboard."""

from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import timezone

from adaptation.constants.enums import (
    WAITING_ON_BY_STATUS,
    ReviewStatus,
    RolloutStatus,
    SlaStatus,
    SlotFeasibilityStatus,
)
from adaptation.models import CourseEditProposal, CourseVersion
from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.domain.slots import compute_slot_feasibility
from adaptation.interactors.common import edit_sla_snapshot, holidays
from adaptation.storages import scoped_queries

WEEKLY_TREND_WEEKS = 12
ATTENTION_STATUSES = (SlaStatus.BREACHED, SlaStatus.AT_RISK)
EDIT_REQUESTED_EVENT = "status_changed:request_edits"
DELIVERY_STAGES = (
    RolloutStatus.WITH_CONTENT_TEAM,
    RolloutStatus.CSI_SEQUENCE_REVIEW,
    RolloutStatus.WITH_PROGRAM_OPS,
)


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


def _slot_overview(actor: Actor, rollouts) -> tuple[dict, list[dict]]:
    calendars = {
        (cal.university_id, cal.term_id): cal
        for cal in scoped_queries.term_calendars(actor)
    }
    holiday_dates = holidays()
    counts = Counter()
    attention: list[dict] = []
    for rollout in rollouts:
        if rollout.status == RolloutStatus.LIVE:
            continue
        result = compute_slot_feasibility(
            calendar=calendars.get((rollout.university_id, rollout.term_id)),
            course=rollout.course,
            rollout=rollout,
            holidays=holiday_dates,
        )
        counts[result.status] += 1
        if result.status in (SlotFeasibilityStatus.OVERFLOW,
                             SlotFeasibilityStatus.FITS_WITH_BUFFER):
            coordinator = rollout.coordinator
            attention.append({
                "rollout_id": rollout.pk,
                "university_code": rollout.university.code,
                "course_code": rollout.course.code,
                "term_code": rollout.term.code,
                "status": rollout.status,
                "slot_status": result.status,
                "slot_status_display": result.status_display,
                "required_slots": result.required_slots,
                "total_available_slots": result.total_available_slots,
                "delta": result.delta,
                "ltp_label": (
                    f"{result.effective_ltp.lecture}-{result.effective_ltp.tutorial}-"
                    f"{result.effective_ltp.practice}"
                ),
                "ltp_source": result.effective_ltp.source,
                "coordinator_name": (coordinator.get_full_name() or coordinator.username)
                if coordinator else "",
            })
    attention.sort(key=lambda row: (0 if row["slot_status"] == SlotFeasibilityStatus.OVERFLOW
                                    else 1, row["delta"] or 0))
    summary = {
        status: counts.get(status, 0)
        for status in (
            SlotFeasibilityStatus.FITS,
            SlotFeasibilityStatus.FITS_WITH_BUFFER,
            SlotFeasibilityStatus.OVERFLOW,
            SlotFeasibilityStatus.ESTIMATE_MISSING,
            SlotFeasibilityStatus.UNCONFIGURED,
        )
    }
    return summary, attention


def _csi_head_queue_total(actor: Actor) -> int:
    """Rollouts plus course base versions and edits coordinators asked the Head to approve."""
    course_ids = scoped_queries.courses(actor).values_list("pk", flat=True)
    pending_courses = (
        CourseVersion.objects.filter(
            course_id__in=course_ids,
            rollout__isnull=True,
            review_status=ReviewStatus.AWAITING_CSI_HEAD,
        ).count()
        + CourseEditProposal.objects.filter(
            course_id__in=course_ids,
            status=ReviewStatus.AWAITING_CSI_HEAD,
        ).count()
    )
    pending_rollouts = scoped_queries.rollouts(actor).filter(
        status=RolloutStatus.AWAITING_CSI_HEAD,
    ).count()
    return pending_rollouts + pending_courses


def _delivery_pipeline(rollouts) -> list[dict]:
    rows = []
    for stage in DELIVERY_STAGES:
        items = [r for r in rollouts if r.status == stage]
        oldest = min((r.status_changed_at for r in items), default=None)
        rows.append({
            "status": stage,
            "label": stage.label,
            "count": len(items),
            "oldest_since": oldest,
        })
    return rows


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
    slot_summary, slot_attention = _slot_overview(actor, rollouts)
    waiting_on = dict(Counter(WAITING_ON_BY_STATUS[r.status] for r in rollouts))
    waiting_on["csi_head"] = _csi_head_queue_total(actor)
    return {
        "rollouts_by_status": dict(Counter(r.status for r in rollouts)),
        "waiting_on": waiting_on,
        "open_edit_requests": len(snapshots),
        "edit_sla": {status: edit_sla.get(status, 0)
                     for status in (SlaStatus.ON_TRACK, SlaStatus.AT_RISK, SlaStatus.BREACHED)},
        "edit_sla_compliance": _sla_compliance(closed),
        "needs_attention": [_attention_row(r, snapshots[r.pk]) for r in attention],
        "slot_feasibility": slot_summary,
        "slot_attention": slot_attention,
        "delivery_pipeline": _delivery_pipeline(rollouts),
        "by_university": [
            {"university_code": code, "total": sum(counter.values()), "by_status": dict(counter)}
            for code, counter in sorted(by_university.items())
        ],
        "weekly_trend": _weekly_trend(actor, closed, now),
        "heatmap": _term_heatmap(actor, rollouts, term_id),
    }
