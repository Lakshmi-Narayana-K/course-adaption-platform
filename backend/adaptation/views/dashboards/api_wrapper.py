from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView
from adaptation.interactors import dashboards


class DashboardView(ActorAPIView):
    def get(self, request):
        return Response(dashboards.dashboard(self.actor, term_id=request.query_params.get("term")))
