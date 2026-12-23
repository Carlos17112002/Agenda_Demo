from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record_event
from apps.billing.permissions import IsSaasAdmin
from apps.tenancy.api import TenantModelViewSet
from apps.tenancy.permissions import HasTenantContext
from apps.tenancy.serializers import request_tenant

from .models import LegalAcceptance, LegalProfile, ServiceConsentAcceptance, ServiceConsentTemplate
from .serializers import SaasLegalProfileSerializer
from .services import public_legal_payload, record_acceptance


class AcceptedConsentIsImmutable(serializers.ValidationError):
    default_detail = "Un documento aceptado no se puede editar; crea una nueva versión."
    default_code = "accepted_consent_is_immutable"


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


class ServiceConsentTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceConsentTemplate
        fields = ["id", "service", "name", "version", "content", "active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        if self.instance and self.instance.acceptances.exists():
            immutable_fields = {"service", "name", "version", "content"}
            if immutable_fields.intersection(attrs):
                raise AcceptedConsentIsImmutable()
        return attrs

    def validate_service(self, service):
        request = self.context["request"]
        tenant = request_tenant(request)
        if tenant is None or service.company_id != tenant.id:
            raise serializers.ValidationError({
                "service": "El servicio debe pertenecer a la empresa activa.",
            })
        return service


class ServiceConsentTemplateViewSet(TenantModelViewSet):
    serializer_class = ServiceConsentTemplateSerializer
    audit_name = "service_consent_template"
    soft_delete = True
    permission_map = {
        "list": "customers.read", "retrieve": "customers.read",
        "create": "legal.manage", "update": "legal.manage",
        "partial_update": "legal.manage", "destroy": "legal.manage",
    }

    def queryset_for_tenant(self, tenant):
        queryset = ServiceConsentTemplate.objects.filter(company=tenant).select_related("service")
        service_id = self.request.query_params.get("service")
        if service_id:
            queryset = queryset.filter(service_id=service_id)
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        return queryset


class ServiceConsentAcceptanceSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="booking.service_name", read_only=True)
    customer_name = serializers.SerializerMethodField()

    class Meta:
        model = ServiceConsentAcceptance
        fields = [
            "id", "template", "booking", "customer", "customer_name", "service_name",
            "version", "content_snapshot", "accepted_at", "ip_address",
        ]
        read_only_fields = fields

    def get_customer_name(self, obj):
        return str(obj.customer)


class ServiceConsentAcceptanceViewSet(TenantModelViewSet):
    branch_scope_fields = ("booking__branch_id",)
    serializer_class = ServiceConsentAcceptanceSerializer
    http_method_names = ["get", "head", "options"]
    permission_map = {"list": "customers.read", "retrieve": "customers.read"}

    def queryset_for_tenant(self, tenant):
        queryset = ServiceConsentAcceptance.objects.filter(company=tenant).select_related(
            "template", "booking", "customer",
        )
        if self.request.query_params.get("booking"):
            queryset = queryset.filter(booking_id=self.request.query_params["booking"])
        if self.request.query_params.get("customer"):
            queryset = queryset.filter(customer_id=self.request.query_params["customer"])
        return queryset
