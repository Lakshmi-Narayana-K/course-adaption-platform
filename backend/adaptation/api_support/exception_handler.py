from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from adaptation.exceptions import DomainError, PermissionDeniedError


def api_exception_handler(exc, context):
    if isinstance(exc, PermissionDeniedError):
        return Response({"detail": exc.message, "code": "permission_denied"},
                        status=status.HTTP_403_FORBIDDEN)
    if isinstance(exc, DomainError):
        return Response({"detail": exc.message, "code": exc.code},
                        status=status.HTTP_400_BAD_REQUEST)
    return exception_handler(exc, context)
