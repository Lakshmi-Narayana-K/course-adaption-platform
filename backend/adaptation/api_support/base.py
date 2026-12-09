from django.contrib.auth import get_user_model
from django.http import Http404
from rest_framework.views import APIView

from adaptation.constants.enums import INTERNAL_ROLES
from adaptation.domain.access_policy import Actor, build_actor


class ActorAPIView(APIView):
    """Resolves the request user to an ``Actor`` once per request."""

    @property
    def actor(self) -> Actor:
        if not hasattr(self.request, "_adaptation_actor"):
            self.request._adaptation_actor = build_actor(self.request.user)
        return self.request._adaptation_actor

    def context(self) -> dict:
        return {"request": self.request, "actor": self.actor}


def get_scoped_or_404(queryset, pk):
    if pk is None:
        return None
    try:
        return queryset.get(pk=pk)
    except (queryset.model.DoesNotExist, ValueError, TypeError) as error:
        raise Http404 from error


def get_scoped_list_or_404(queryset, pks) -> list:
    pks = list(dict.fromkeys(pks or []))
    found = list(queryset.filter(pk__in=pks))
    if len(found) != len(pks):
        raise Http404
    return found


def get_internal_user_or_404(user_id):
    """Assignment pickers: only active users with an internal platform role."""
    if user_id is None:
        return None
    User = get_user_model()
    try:
        return User.objects.get(pk=user_id, is_active=True, profile__role__in=INTERNAL_ROLES)
    except User.DoesNotExist as error:
        raise Http404 from error


def query_list(request, name: str) -> list[str]:
    """Accepts ``?status=a,b`` or repeated ``?status=a&status=b``."""
    values: list[str] = []
    for raw in request.query_params.getlist(name):
        values.extend(part for part in raw.split(",") if part)
    return values
