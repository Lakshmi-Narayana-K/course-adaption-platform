from django.conf import settings
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from adaptation.api_support.base import ActorAPIView
from adaptation.api_support.permissions import FeatureEnabled
from adaptation.domain.access_policy import build_actor
from adaptation.exceptions import PermissionDeniedError
from adaptation.models import UserProfile
from adaptation.presenters.inputs import LoginInput
from adaptation.presenters.serializers import AuthUserSerializer

DEMO_PASSWORD = "demo1234"


class LoginView(ActorAPIView):
    permission_classes = [AllowAny, FeatureEnabled]
    authentication_classes: list = []

    def post(self, request):
        payload = LoginInput(data=request.data)
        payload.is_valid(raise_exception=True)
        user = authenticate(request, **payload.validated_data)
        if user is None:
            return Response({"detail": "Invalid username or password."},
                            status=status.HTTP_400_BAD_REQUEST)
        actor = build_actor(user)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": AuthUserSerializer((user, actor)).data})


class LogoutView(ActorAPIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(ActorAPIView):
    def get(self, request):
        return Response(AuthUserSerializer((request.user, self.actor)).data)


class DemoUsersView(ActorAPIView):
    """Lists seeded demo accounts for the login screen; disabled outside demo setups."""

    permission_classes = [AllowAny, FeatureEnabled]
    authentication_classes: list = []

    def get(self, request):
        if not settings.DEMO_LOGIN_ENABLED:
            raise PermissionDeniedError("Demo login is disabled.")
        profiles = UserProfile.objects.select_related("user", "university").filter(
            user__is_active=True, user__username__startswith="demo_"
        ).order_by("role", "user__username")
        return Response({
            "password": DEMO_PASSWORD,
            "users": [
                {
                    "username": profile.user.username,
                    "full_name": profile.user.get_full_name(),
                    "role": profile.role,
                    "role_display": profile.get_role_display(),
                    "university_code": profile.university.code if profile.university else None,
                }
                for profile in profiles
            ],
        })
