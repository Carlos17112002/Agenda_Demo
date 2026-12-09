from django.conf import settings
from django.core import signing
from django.utils import timezone
from PIL import Image
from rest_framework import serializers

from apps.identity.models import Membership, PermissionGrant

from .branding import booking_url
from .models import Branch, Company, TenantContext
from .validators import (
    RESERVED_COMPANY_SLUGS,
    validate_company_slug,
    validate_hex_color,
    validate_timezone,
)

MAX_LOGO_BYTES = 2 * 1024 * 1024
MAX_LOGO_DIMENSION = 4000
LOGO_FORMATS = {"PNG", "JPEG", "WEBP"}


def request_tenant(request):
    from .authentication import resolve_tenant
    return getattr(request, "tenant", None) or resolve_tenant(request, request.user)

class CompanySerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    logo_url = serializers.SerializerMethodField()
    booking_url = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id", "name", "display_name", "slug", "logo_url", "primary_color",
            "secondary_color", "dark_primary_color", "dark_secondary_color",
            "theme_mode", "booking_url", "legal_name",
            "tax_identifier", "status", "created_at",
        ]
        read_only_fields = fields

    def get_display_name(self, company):
        return company.display_name or company.name

    def get_logo_url(self, company):
        if not company.logo:
            return ""
        request = self.context.get("request")
        return request.build_absolute_uri(company.logo.url) if request else company.logo.url

    def get_booking_url(self, company):
        return booking_url(company)


class CompanyBrandingSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(max_length=180, required=False, allow_blank=True)
    primary_color = serializers.CharField(
        max_length=7, required=False, validators=[validate_hex_color],
    )
    secondary_color = serializers.CharField(
        max_length=7, required=False, validators=[validate_hex_color],
    )
    dark_primary_color = serializers.CharField(
        max_length=7, required=False, validators=[validate_hex_color],
    )
    dark_secondary_color = serializers.CharField(
        max_length=7, required=False, validators=[validate_hex_color],
    )
    slug = serializers.SlugField(
        max_length=100, required=False, validators=[validate_company_slug],
    )

    class Meta:
        model = Company
        fields = [
            "display_name", "primary_color", "secondary_color", "dark_primary_color",
            "dark_secondary_color", "theme_mode", "slug",
        ]

    def validate_slug(self, slug):
        slug = slug.lower()
        if slug in RESERVED_COMPANY_SLUGS:
            raise serializers.ValidationError("Este identificador está reservado por la plataforma.")
        taken = Company.objects.filter(slug__iexact=slug).exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("Este identificador de empresa ya está ocupado.")
        return slug

    def validate_display_name(self, display_name):
        return display_name.strip()


class CompanyLogoSerializer(serializers.Serializer):
    logo = serializers.ImageField()

    def validate_logo(self, logo):
        if logo.size > MAX_LOGO_BYTES:
            raise serializers.ValidationError("El logo no puede superar 2 MB.")
        try:
            image = Image.open(logo)
            image_format = image.format
            width, height = image.size
            image.verify()
        except Exception:
            raise serializers.ValidationError(
                "El logo debe ser una imagen PNG, JPEG o WebP válida."
            )
        finally:
            logo.seek(0)
        if image_format not in LOGO_FORMATS:
            raise serializers.ValidationError("El logo debe ser PNG, JPEG o WebP.")
        if width > MAX_LOGO_DIMENSION or height > MAX_LOGO_DIMENSION:
            raise serializers.ValidationError("El logo no puede superar 4000 × 4000 px.")
        return logo

class TenantContextSerializer(serializers.ModelSerializer):
    company = serializers.PrimaryKeyRelatedField(queryset=Company.objects.all())
    company_name = serializers.CharField(source="company.name", read_only=True)
    class Meta:
        model = TenantContext
        fields = ["id", "company", "company_name", "expires_at"]
        read_only_fields = ["id", "company_name", "expires_at"]

    def validate_company(self, company):
        user = self.context["request"].user
        if not user.memberships.filter(company=company, active=True).exists():
            raise serializers.ValidationError("No tienes una membresía activa en esta empresa.")
        if company.status not in [Company.Status.ACTIVE, Company.Status.TRIAL]:
            raise serializers.ValidationError("La empresa no está habilitada.")
        return company

    def validate(self, attrs):
        user = self.context["request"].user
        if TenantContext.objects.filter(user=user, expires_at__gt=timezone.now()).count() >= 20:
            raise serializers.ValidationError("Se alcanzó el máximo de contextos activos.")
        return attrs

    def create(self, validated_data):
        from datetime import timedelta
        return TenantContext.objects.create(user=self.context["request"].user,
            expires_at=timezone.now() + timedelta(hours=8), **validated_data)

def validate_new_company_email(email):
    from apps.identity.models import User
    user = User.objects.filter(email__iexact=email).first()
    if user is not None:
        if user.is_active:
            raise serializers.ValidationError(
                "Ya existe una cuenta con este correo. Inicia sesión."
            )
        raise serializers.ValidationError(
            "Ya existe un registro pendiente con este correo. "
            "Revisa tu correo o solicita un reenvío."
        )
    return email


def validate_new_company_slug(slug):
    if Company.objects.filter(slug=slug).exists():
        raise serializers.ValidationError("Este identificador de empresa ya está ocupado.")
    return slug


def suggest_company_slug(name):
    from django.utils.text import slugify
    base = slugify(name)[:90] or "empresa"
    candidate, suffix = base, 2
    while (Company.objects.filter(slug=candidate).exists()
           or candidate in RESERVED_COMPANY_SLUGS):
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def generate_temporary_password():
    from django.utils.crypto import get_random_string
    return f"{get_random_string(12)}-Aa1!"


def provision_company(*, company_name, slug, email, password, first_name="",
                      source, request=None, actor=None, plan=None, trial_days=None,
                      verified=True):
    from django.db import transaction

    from apps.audit.models import AuditEvent
    from apps.identity.models import User
    with transaction.atomic():
        company = Company.objects.create(name=company_name, slug=slug)
        user = User.objects.create_user(username=email, email=email, password=password,
                                        first_name=first_name, is_active=verified)
        Membership.objects.create(user=user, company=company, role=Membership.Role.OWNER)
        from apps.billing.services import default_plan, start_subscription
        subscription = None
        if verified:
            plan = plan or default_plan()
            if plan:
                subscription = start_subscription(
                    company, plan, trial_days=trial_days, actor=actor or user,
                )
        AuditEvent.objects.create(company=company, actor=actor or user,
            action="company.registered", entity_type="Company", entity_id=str(company.id),
            metadata={
                "source": source,
                "plan": plan.code if plan else None,
                "remote_addr": request.META.get("REMOTE_ADDR") if request else None,
                "user_agent": (request.META.get("HTTP_USER_AGENT", "")[:240] if request else ""),
            })
    return company, user, subscription


class CompanyRegistrationSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=180)
    slug = serializers.SlugField(max_length=100, required=False, allow_blank=True)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=12, max_length=128)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    plan = serializers.CharField()
    consent = serializers.BooleanField()

    def validate_email(self, email):
        return validate_new_company_email(email)

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError(
                "Debes aceptar los términos y la política de privacidad."
            )
        return value

    def validate_slug(self, slug):
        return validate_new_company_slug(slug) if slug else ""

    def validate_plan(self, code):
        from apps.billing.models import Plan
        plan = Plan.objects.filter(code=code, active=True).first()
        if plan is None:
            raise serializers.ValidationError("El plan no está disponible.")
        return plan

    def validate_password(self, password):
        from django.contrib.auth.password_validation import validate_password
        validate_password(password)
        return password

    def create(self, validated_data):
        from .verification import send_verification_email
        company_name = validated_data["company_name"]
        plan = validated_data.get("plan")
        company, user, _ = provision_company(
            company_name=company_name,
            slug=validated_data.get("slug") or suggest_company_slug(company_name),
            email=validated_data.pop("email"),
            password=validated_data.pop("password"),
            first_name=validated_data.pop("first_name", ""),
            source="public_registration",
            request=self.context.get("request"),
            plan=plan,
            verified=False,
        )
        send_verification_email(user, plan=plan)

        from apps.legal.models import LegalAcceptance
        from apps.legal.services import record_acceptance

        record_acceptance(
            company=company, user=user,
            kind=LegalAcceptance.Kind.SELF_SIGNUP,
            request=self.context.get("request"),
        )
        return company, user


class SaasCompanyCreateSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=180)
    slug = serializers.SlugField(max_length=100)
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    password = serializers.CharField(
        write_only=True, min_length=12, max_length=128, required=False,
    )
    plan = serializers.CharField(required=False)
    trial_days = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=365)
    consent = serializers.BooleanField(
        error_messages={
            "required": "Debes declarar que cuentas con la autorización del cliente."
        },
    )

    def validate_email(self, email):
        return validate_new_company_email(email)

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError(
                "Debes declarar que cuentas con la autorización del cliente."
            )
        return value

    def validate_slug(self, slug):
        return validate_new_company_slug(slug)

    def validate_password(self, password):
        from django.contrib.auth.password_validation import validate_password
        validate_password(password)
        return password

    def validate_plan(self, code):
        from apps.billing.models import Plan
        plan = Plan.objects.filter(code=code, active=True).first()
        if plan is None:
            raise serializers.ValidationError("El plan no está disponible.")
        return plan

    def create(self, validated_data):
        request = self.context.get("request")
        password = validated_data.pop("password", None) or generate_temporary_password()
        company, user, subscription = provision_company(
            company_name=validated_data["company_name"],
            slug=validated_data["slug"],
            email=validated_data["email"],
            password=password,
            first_name=validated_data.get("first_name", ""),
            source="saas_console",
            request=request,
            actor=request.user,
            plan=validated_data.get("plan"),
            trial_days=validated_data.get("trial_days"),
        )

        from apps.legal.models import LegalAcceptance
        from apps.legal.services import record_acceptance

        record_acceptance(
            company=company, user=request.user,
            kind=LegalAcceptance.Kind.SAAS_PROVISIONING, request=request,
        )
        return {
            "company": company, "user": user, "password": password,
            "subscription": subscription,
        }

class TenantOwnedSerializer(serializers.ModelSerializer):
    """Tenant-owned records: company is always derived from the server context."""

    company = serializers.UUIDField(source="company_id", read_only=True)

    def to_internal_value(self, data):
        if "company" in data:
            raise serializers.ValidationError({"company": "La empresa se asigna desde el contexto autenticado."})
        return super().to_internal_value(data)

class BranchSerializer(TenantOwnedSerializer):
    timezone = serializers.CharField(max_length=64, required=False, validators=[validate_timezone])

    class Meta:
        model = Branch
        fields = ["id", "company", "name", "code", "address", "timezone", "active",
                  "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        tenant = getattr(self.context.get("request"), "tenant", None)
        code = attrs.get("code", getattr(self.instance, "code", None))
        if tenant and code:
            duplicates = Branch.objects.filter(company=tenant, code=code)
            if self.instance:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError(
                    {"code": "Ya existe una sucursal con ese código en la empresa."}
                )
        return attrs


class BulkActiveUpdateSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False,
    )
    active = serializers.BooleanField()

    def validate_ids(self, ids):
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("No se pueden repetir identificadores.")
        return ids


class PermissionGrantSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissionGrant
        fields = ["id", "membership", "permission", "effect", "branch", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        request = self.context["request"]
        membership = attrs.get("membership", getattr(self.instance, "membership", None))
        branch = attrs.get("branch", getattr(self.instance, "branch", None))
        if branch and membership and branch.company_id != membership.company_id:
            raise serializers.ValidationError("La sucursal y la membresía deben pertenecer a la misma empresa.")
        from .permissions import PERMISSION_CATALOG

        tenant = getattr(request, "tenant", None)
        if tenant and membership and membership.company_id != tenant.id:
            raise serializers.ValidationError(
                {"membership": "La membresía no pertenece a la empresa activa."}
            )
        permission = attrs.get("permission", getattr(self.instance, "permission", None))
        if permission and permission not in PERMISSION_CATALOG:
            raise serializers.ValidationError({"permission": "Permiso desconocido."})
        if request.user.is_superuser:
            return attrs
        actor = request.user.memberships.filter(company=membership.company, active=True).first() if membership else None
        if not actor or actor.role not in ["owner", "admin"]:
            raise serializers.ValidationError("Solo el propietario o administrador puede gestionar permisos.")
        if membership.role in ["owner", "admin"] and actor.role != "owner":
            raise serializers.ValidationError("Solo el propietario puede modificar permisos de administración.")
        return attrs


class VerifyEmailSerializer(serializers.Serializer):
    token = serializers.CharField()

    def validate_token(self, token):
        from apps.identity.models import User
        try:
            payload = signing.loads(
                token, salt="identity.email-verification",
                max_age=settings.EMAIL_VERIFICATION_TIMEOUT,
            )
        except (signing.BadSignature, signing.SignatureExpired):
            raise serializers.ValidationError("El enlace no es válido o venció.")
        user = User.objects.filter(pk=payload.get("uid")).first()
        if user is None:
            raise serializers.ValidationError("El enlace no es válido o venció.")
        if user.is_active:
            raise serializers.ValidationError("La cuenta ya está verificada.")
        self._user = user
        self._plan_code = payload.get("plan") or ""
        return token

    def create(self, validated_data):
        from django.db import transaction

        from apps.audit.services import record_event
        from apps.billing.models import Plan
        from apps.billing.services import default_plan, start_subscription
        user = self._user
        with transaction.atomic():
            user.is_active = True
            user.save(update_fields=["is_active"])
            company = user.memberships.select_related("company").get(active=True).company
            plan = Plan.objects.filter(code=self._plan_code, active=True).first()
            plan = plan or default_plan()
            subscription = start_subscription(company, plan, actor=user) if plan else None
            record_event(
                company=company, actor=user, action="company.email_verified",
                instance=company, metadata={"plan": plan.code if plan else None},
            )
        return user, company, subscription


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def create(self, validated_data):
        from apps.audit.models import AuditEvent
        from apps.billing.models import Plan
        from apps.identity.models import User

        from .verification import send_verification_email
        user = User.objects.filter(
            email__iexact=validated_data["email"], is_active=False,
        ).first()
        if user is not None:
            membership = user.memberships.filter(active=True).select_related("company").first()
            if membership is not None:
                event = AuditEvent.objects.filter(
                    company=membership.company, action="company.registered",
                ).order_by("-occurred_at").first()
                code = (event.metadata or {}).get("plan") if event else None
                plan = Plan.objects.filter(code=code, active=True).first() if code else None
                send_verification_email(user, plan=plan)
        return validated_data["email"]
