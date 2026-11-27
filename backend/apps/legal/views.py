from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record_event
from apps.billing.permissions import IsSaasAdmin
from apps.tenancy.permissions import HasTenantContext

from .models import LegalAcceptance, LegalProfile
from .serializers import SaasLegalProfileSerializer
from .services import public_legal_payload, record_acceptance


class PublicLegalView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(public_legal_payload())


class SaasLegalView(APIView):
    permission_classes = [IsAuthenticated, IsSaasAdmin]

    def get(self, request):
        profile = LegalProfile.get_solo()
        return Response(SaasLegalProfileSerializer(profile).data)

    def patch(self, request):
        profile = LegalProfile.get_solo()
        serializer = SaasLegalProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()
        record_event(
            company=None, actor=request.user, action="legal.profile_updated",
            instance=profile, metadata={"fields": sorted(serializer.validated_data)},
        )
        return Response(SaasLegalProfileSerializer(profile).data)


class LegalAcceptView(APIView):
    permission_classes = [IsAuthenticated, HasTenantContext]

    def post(self, request):
        acceptance = record_acceptance(
            company=request.tenant, user=request.user,
            kind=LegalAcceptance.Kind.APP_FIRST_LOGIN, request=request,
        )
        return Response({
            "accepted_at": acceptance.accepted_at.isoformat(),
            "terms_version": acceptance.terms_version,
            "privacy_version": acceptance.privacy_version,
        })
