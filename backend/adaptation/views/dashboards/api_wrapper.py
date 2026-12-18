from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView
from adaptation.interactors import dashboards


class DashboardView(ActorAPIView):
    def get(self, request):
        sem = request.query_params.get("semester_number")
        semester_number = int(sem) if sem and sem.isdigit() else None
        return Response(
            dashboards.dashboard(
                self.actor,
                term_id=request.query_params.get("term"),
                batch_id=request.query_params.get("batch"),
                semester_number=semester_number,
            )
        )
