from django.conf import settings
from rest_framework.permissions import BasePermission


class FeatureEnabled(BasePermission):
    message = "The course adaptation platform is not enabled."

    def has_permission(self, request, view) -> bool:
        return bool(settings.COURSE_ADAPTATION_ENABLED)
