from django.conf import settings
from django.utils.crypto import constant_time_compare
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .services import send_due_reminders

# Below the web server's 60 s limit, leaving room for one slow delivery.
RUN_SECONDS = 25


class SendBookingRemindersView(APIView):
    """Entry point for the external scheduler (GitHub Actions)."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "booking_reminders"

    def post(self, request):
        expected = settings.BOOKING_REMINDERS_TOKEN
        if not expected or not constant_time_compare(
            request.headers.get("x-reminders-token", ""), expected,
        ):
            return Response({"detail": "No autorizado."}, status=status.HTTP_401_UNAUTHORIZED)
        if settings.EMAIL_DELIVERY_DISABLED:
            return Response({"detail": "El envío de correos está desactivado."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(send_due_reminders(max_seconds=RUN_SECONDS))
