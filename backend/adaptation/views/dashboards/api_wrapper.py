from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView
from adaptation.constants.enums import Role
from adaptation.exceptions import DomainError, PermissionDeniedError
from adaptation.interactors import dashboards
from adaptation.models import NotificationLog
from adaptation.presenters.serializers import NotificationLogSerializer

NOTIFICATION_LOG_LIMIT = 200


class CsiDashboardView(ActorAPIView):
    def get(self, request):
        if self.actor.role not in {Role.CSI_COORDINATOR, Role.LEADERSHIP}:
            raise PermissionDeniedError("The CSI dashboard is for CSI & Infra and leadership.")
        return Response(dashboards.csi_dashboard(self.actor))


class ContentDashboardView(ActorAPIView):
    def get(self, request):
        if not self.actor.is_internal:
            raise PermissionDeniedError("The content dashboard is for internal teams.")
        return Response(dashboards.content_dashboard(self.actor))


class LeadershipDashboardView(ActorAPIView):
    def get(self, request):
        if not self.actor.is_internal:
            raise PermissionDeniedError("The leadership dashboard is for internal teams.")
        stuck_days = request.query_params.get("stuck_days")
        if stuck_days is not None and (not stuck_days.isdigit() or int(stuck_days) < 1):
            raise DomainError("stuck_days must be a positive whole number.")
        return Response(dashboards.leadership_dashboard(
            self.actor,
            term_id=request.query_params.get("term"),
            stuck_days=int(stuck_days) if stuck_days else None,
        ))


class NotificationLogListView(ActorAPIView):
    def get(self, request):
        if self.actor.role not in {Role.CSI_COORDINATOR, Role.LEADERSHIP}:
            raise PermissionDeniedError("Only CSI and leadership can view the notification log.")
        logs = NotificationLog.objects.all()[:NOTIFICATION_LOG_LIMIT]
        return Response(NotificationLogSerializer(logs, many=True).data)
