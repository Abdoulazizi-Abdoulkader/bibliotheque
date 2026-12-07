"""Erreurs de l'API : une règle métier violée → 400 `{"detail", "code"}`."""

from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.common.services import ServiceError


def gestionnaire(exc, context):
    if isinstance(exc, ServiceError):
        return Response({"detail": exc.message, "code": exc.code}, status=400)
    return exception_handler(exc, context)
