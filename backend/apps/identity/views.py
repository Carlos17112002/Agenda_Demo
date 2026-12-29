from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
import logging
from urllib.parse import quote
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.utils import timezone
from django.conf import settings
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from .authentication import revoke_user_tokens
from .client_ip import client_ip as _client_ip

User = get_user_model()
logger = logging.getLogger("agenda.security")


def _masked_email(value):
    email = str(value or "")
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    return f"{local[:1]}***@{domain}"


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"

class PasswordChangeRateThrottle(UserRateThrottle):
    scope = "password_change"

class PasswordResetRateThrottle(AnonRateThrottle):
    scope = "password_reset"

class PasswordResetConfirmRateThrottle(AnonRateThrottle):
    scope = "password_reset_confirm"

def user_payload(user):
    return {
        "id": str(user.id),
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_saas_admin": user.is_saas_admin,
        "is_superuser": user.is_superuser,
        "must_change_password": user.must_change_password,
    }


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        request = self.context.get("request")
        logger.info(
            "login_succeeded user_id=%s email=%s ip=%s",
            self.user.pk, _masked_email(self.user.email), _client_ip(request),
        )
        data["user"] = user_payload(self.user)
        return data


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [LoginRateThrottle]


class SessionRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except User.DoesNotExist as error:
            # The library lets a deleted account surface as a server error.
            raise InvalidToken() from error


class SessionRefreshView(TokenRefreshView):
    serializer_class = SessionRefreshSerializer


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(user_payload(request.user), status=status.HTTP_200_OK)

class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

class LogoutView(APIView):
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = RefreshToken(serializer.validated_data["refresh"])
        if str(token.get("user_id")) != str(request.user.pk):
            return Response({"detail": "Token inválido."}, status=status.HTTP_400_BAD_REQUEST)
        token.blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)

class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetRateThrottle]
    def post(self, request):
        if settings.EMAIL_DELIVERY_DISABLED:
            return Response(
                {"detail": "La recuperación de contraseña está temporalmente deshabilitada porque el correo no está configurado."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], is_active=True).first()
        if user:
            token = signing.dumps({"uid": str(user.pk), "epoch": int(user.jwt_valid_after.timestamp()) if user.jwt_valid_after else 0}, salt="identity.password-reset")
            # In the fragment, so the token never reaches the panel's server logs.
            link = f"{settings.AGENDA_WEB_BASE_URL}/restablecer#token={quote(token, safe='')}"
            greeting = f"Hola {user.first_name}:" if user.first_name else "Hola:"
            body = (
                f"{greeting}\n\n"
                "Recibimos una solicitud para cambiar tu contraseña de AGENDA. "
                "Elige una nueva en este enlace:\n\n"
                f"{link}\n\n"
                "El enlace vence en una hora y sirve una sola vez. "
                "Si no lo pediste, ignora este mensaje: tu contraseña no cambiará.\n"
            )
            try:
                send_mail("Restablece tu contraseña", body, None, [user.email])
            except Exception:
                # An error response would reveal that the account exists.
                logger.exception("password_reset_email_failed user_id=%s", user.pk)
        return Response({"detail": "Si la cuenta existe, enviaremos instrucciones para restablecer la contraseña."}, status=status.HTTP_200_OK)

class PasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=12, max_length=128)
    def validate(self, attrs):
        try:
            payload = signing.loads(attrs["token"], salt="identity.password-reset", max_age=settings.PASSWORD_RESET_TIMEOUT)
            user = User.objects.get(pk=payload["uid"], is_active=True)
        except (signing.BadSignature, signing.SignatureExpired, User.DoesNotExist, KeyError, ValueError):
            logger.warning(
                "password_reset_invalid_token ip=%s",
                _client_ip(self.context.get("request")),
            )
            raise serializers.ValidationError({"token": "El enlace no es válido o venció. Pide uno nuevo."})
        epoch = int(user.jwt_valid_after.timestamp()) if user.jwt_valid_after else 0
        if payload.get("epoch") != epoch:
            raise serializers.ValidationError({"token": "Este enlace ya se usó o dejó de ser válido. Pide uno nuevo."})
        validate_password(attrs["new_password"], user=user)
        attrs["_user"] = user
        return attrs

class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetConfirmRateThrottle]
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(
            data=request.data, context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["_user"]
        user.set_password(serializer.validated_data["new_password"])
        user.must_change_password = False
        user.jwt_valid_after = timezone.now()
        user.save(update_fields=["password", "must_change_password", "jwt_valid_after"])
        revoke_user_tokens(user)
        return Response({"detail": "La contraseña fue actualizada. Inicia sesión nuevamente."})


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=12, max_length=128)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError(
                {"current_password": "La contraseña actual no es correcta."}
            )
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": "La nueva contraseña debe ser distinta a la actual."}
            )
        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"new_password": list(error.messages)}) from error
        return attrs


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeRateThrottle]

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data, context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        revoke_user_tokens(user)
        refresh = RefreshToken.for_user(user)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "must_change_password": False,
        })

# Create your views here.
