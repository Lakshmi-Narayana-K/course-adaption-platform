from django.db.models import Q

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from adaptation.api_support.base import (
    ActorAPIView,
    get_coordinator_or_404,
    get_scoped_list_or_404,
    get_scoped_or_404,
    query_list,
)
from adaptation.constants.enums import STATUS_AS_SEEN_BY_UNIVERSITY
from adaptation.domain.slots import compute_slot_feasibility
from adaptation.interactors import courses as course_interactors
from adaptation.interactors import rollouts as rollout_interactors
from adaptation.interactors.common import holidays
from adaptation.presenters.inputs import (
    BulkTransitionInput,
    ContentStageInput,
    DeclineAdaptationInput,
    EditsInput,
    RaiseForApprovalInput,
    RequestAdaptationInput,
    RequestedEditInput,
    RolloutUpdateInput,
    SlotPlanningInput,
    TransitionInput,
    VersionInput,
)
from adaptation.presenters.serializers import (
    CourseVersionSerializer,
    RolloutDetailSerializer,
    RolloutListSerializer,
)
from adaptation.storages import scoped_queries


class RolloutListView(ActorAPIView):
    def get(self, request):
        rollouts = scoped_queries.rollouts(self.actor)
        filters = {
            "university_id__in": query_list(request, "university"),
            "course_id__in": query_list(request, "course"),
            "term_id__in": query_list(request, "term"),
            "batch_id__in": query_list(request, "batch"),
        }
        rollouts = rollouts.filter(**{key: value for key, value in filters.items() if value})
        if sem := request.query_params.get("semester_number"):
            if sem.isdigit():
                rollouts = rollouts.filter(semester_number=int(sem))
        if search := (request.query_params.get("search") or request.query_params.get("q") or "").strip():
            rollouts = rollouts.filter(
                Q(course__code__icontains=search)
                | Q(course__title__icontains=search)
                | Q(university__code__icontains=search)
                | Q(university__name__icontains=search)
                | Q(term__code__icontains=search)
                | Q(batch__name__icontains=search)
            )
        if statuses := query_list(request, "status"):
            rollouts = rollouts.filter(status__in=self._as_stored_statuses(statuses))
        if request.query_params.get("coordinator") == "me":
            rollouts = rollouts.filter(coordinator=request.user)
        if (not self.actor.is_university_scoped
                and (team_ids := query_list(request, "content_team"))):
            rollouts = rollouts.filter(content_team_id__in=team_ids)
        context = self.context()
        if not self.actor.is_university_scoped:
            cal_map = {}
            batch_cal_map = {}
            for cal in scoped_queries.term_calendars(self.actor):
                if cal.batch_id and cal.semester_number:
                    batch_cal_map[(cal.university_id, cal.batch_id, cal.semester_number)] = cal
                elif cal.term_id:
                    cal_map[(cal.university_id, cal.term_id)] = cal
            holiday_dates = holidays()
            context.update(
                calendars_by_key=cal_map,
                batch_calendars_by_key=batch_cal_map,
                holiday_dates=holiday_dates,
            )
            if slot_statuses := set(query_list(request, "slot_status")):
                rollouts = [
                    r for r in rollouts
                    if compute_slot_feasibility(
                        calendar=(
                            batch_cal_map.get((r.university_id, r.batch_id, r.semester_number))
                            if r.batch_id and r.semester_number else None
                        ) or cal_map.get((r.university_id, r.term_id)),
                        course=r.course,
                        rollout=r,
                        holidays=holiday_dates,
                    ).status in slot_statuses
                ]
        return Response(RolloutListSerializer(rollouts, many=True, context=context).data)

    def _as_stored_statuses(self, statuses: list[str]) -> list[str]:
        """Universities filter by the status they see; internal ones match as their masked one."""
        if not self.actor.is_university_scoped:
            return statuses
        visible = [status for status in statuses if status not in STATUS_AS_SEEN_BY_UNIVERSITY]
        return visible + [internal for internal, seen in STATUS_AS_SEEN_BY_UNIVERSITY.items()
                          if seen in visible]

    def post(self, request):
        """Raise a course's latest base version for one or more universities in a batch-semester or term."""
        payload = RaiseForApprovalInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        term = (
            get_scoped_or_404(scoped_queries.terms(self.actor), data["term_id"])
            if data.get("term_id") else None
        )
        batch = (
            get_scoped_or_404(scoped_queries.batches(self.actor), data["batch_id"])
            if data.get("batch_id") else None
        )
        created = rollout_interactors.raise_for_approval(
            self.actor,
            course=get_scoped_or_404(scoped_queries.courses(self.actor), data["course_id"]),
            term=term,
            batch=batch,
            semester_number=data.get("semester_number"),
            universities=get_scoped_list_or_404(scoped_queries.universities(self.actor),
                                                data["university_ids"]),
            coordinator=get_coordinator_or_404(data.get("coordinator_id")),
            ask_csi_head=data["ask_csi_head"],
            is_tentative=data["is_tentative"],
            initiated_by_side=data["initiated_by_side"],
            start_in_prep=data["start_in_prep"],
        )
        return Response(RolloutListSerializer(created, many=True, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class RequestAdaptationView(ActorAPIView):
    def post(self, request):
        payload = RequestAdaptationInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        term = (
            get_scoped_or_404(scoped_queries.terms(self.actor), data["term_id"])
            if data.get("term_id") else None
        )
        batch = (
            get_scoped_or_404(scoped_queries.batches(self.actor), data["batch_id"])
            if data.get("batch_id") else None
        )
        rollout = rollout_interactors.request_adaptation(
            self.actor,
            course=get_scoped_or_404(scoped_queries.courses(self.actor, catalog=True),
                                     data["course_id"]),
            term=term,
            batch=batch,
            semester_number=data.get("semester_number"),
            note=data["note"],
            is_tentative=data["is_tentative"],
        )
        return Response(
            RolloutDetailSerializer(rollout, context=self.context()).data,
            status=status.HTTP_201_CREATED,
        )


class RolloutSwitchBaseView(ActorAPIView):
    """Explicitly switch an in-progress rollout to the course's latest approved base (#9, #42)."""

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        rollout = course_interactors.switch_rollout_to_latest_base(self.actor, rollout)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class DeclineAdaptationView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = DeclineAdaptationInput(data=request.data)
        payload.is_valid(raise_exception=True)
        rollout_interactors.decline_adaptation_request(
            self.actor, rollout, reason=payload.validated_data["reason"],
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RolloutDetailView(ActorAPIView):
    def get(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)

    def patch(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = RolloutUpdateInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        if "coordinator_id" in data:
            data["coordinator"] = get_coordinator_or_404(data.pop("coordinator_id"))
        rollout = rollout_interactors.update_rollout(self.actor, rollout, data)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutTransitionView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = TransitionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        team_id = data.get("content_team_id")
        rollout = rollout_interactors.transition_rollout(
            self.actor, rollout, action=data["action"], note=data["reason"],
            on_behalf_of=data["on_behalf_of"],
            content_team=get_scoped_or_404(scoped_queries.content_teams(self.actor), team_id)
            if team_id else None,
            approval_reference_url=data["approval_reference_url"],
            learning_portal_url=data["learning_portal_url"],
            prod_sequence_url=data["prod_sequence_url"],
            estimated_slots_required=data.get("estimated_slots_required"),
            available_slots_note=data["available_slots_note"],
            teachos_reference=data["teachos_reference"],
            edits=data["edits"],
            bos_meeting_date=data.get("bos_meeting_date"),
            bos_resolution_reference=data.get("bos_resolution_reference", ""),
            bos_minutes_url=data.get("bos_minutes_url", ""),
            resend_same_version=data.get("resend_same_version", False),
        )
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutContentStageView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = ContentStageInput(data=request.data)
        payload.is_valid(raise_exception=True)
        rollout = rollout_interactors.update_content_stage(self.actor, rollout,
                                                           **payload.validated_data)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutEditsView(ActorAPIView):
    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = EditsInput(data=request.data)
        payload.is_valid(raise_exception=True)
        rollout = rollout_interactors.add_requested_edits(self.actor, rollout,
                                                          **payload.validated_data)
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutRequestedEditView(ActorAPIView):
    def post(self, request, pk, edit_id):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        edit = get_scoped_or_404(rollout.requested_edits.all(), edit_id)
        payload = RequestedEditInput(data=request.data)
        payload.is_valid(raise_exception=True)
        rollout_interactors.mark_requested_edit(self.actor, edit, **payload.validated_data)
        rollout.refresh_from_db()
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)


class RolloutBulkTransitionView(ActorAPIView):
    """Apply one action (e.g. the Head approving a whole course) to several rollouts."""

    def post(self, request):
        payload = BulkTransitionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        rollouts = rollout_interactors.bulk_transition(
            self.actor,
            get_scoped_list_or_404(scoped_queries.rollouts(self.actor), data["rollout_ids"]),
            action=data["action"], note=data["reason"],
        )
        return Response(RolloutListSerializer(rollouts, many=True, context=self.context()).data)


class RolloutVersionListView(ActorAPIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = VersionInput(data=request.data)
        payload.is_valid(raise_exception=True)
        version = course_interactors.upload_rollout_version(
            self.actor, rollout, **payload.validated_data
        )
        return Response(CourseVersionSerializer(version, context=self.context()).data,
                        status=status.HTTP_201_CREATED)


class RolloutSlotPlanningView(ActorAPIView):
    """Update slot estimates and negotiated extra buffer slots on a rollout."""

    def patch(self, request, pk):
        rollout = get_scoped_or_404(scoped_queries.rollouts(self.actor), pk)
        payload = SlotPlanningInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        rollout = rollout_interactors.update_slot_planning(
            self.actor, rollout, dict(payload.validated_data)
        )
        return Response(RolloutDetailSerializer(rollout, context=self.context()).data)
