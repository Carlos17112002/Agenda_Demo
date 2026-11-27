from django.conf import settings

from .models import LegalAcceptance, LegalProfile
from .versions import (
    LEGAL_COOKIE_VERSION, LEGAL_EFFECTIVE_DATE, LEGAL_PRIVACY_VERSION,
    LEGAL_TERMS_VERSION,
)


def legal_links():
    base = settings.AGENDA_WEB_BASE_URL
    return {
        "terms": f"{base}/legal/terminos",
        "privacy": f"{base}/legal/privacidad",
        "cookies": f"{base}/legal/cookies",
        "refunds": f"{base}/legal/reembolsos",
    }


def public_legal_payload():
    profile = LegalProfile.get_solo()
    return {
        "legal_name": profile.legal_name,
        "tax_id": profile.tax_id,
        "address": profile.address,
        "contact_email": profile.contact_email,
        "phone": profile.phone,
        "terms_version": LEGAL_TERMS_VERSION,
        "privacy_version": LEGAL_PRIVACY_VERSION,
        "cookie_version": LEGAL_COOKIE_VERSION,
        "effective_date": LEGAL_EFFECTIVE_DATE,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        "complete": bool(profile.tax_id and profile.contact_email),
    }


def _request_metadata(request):
    if request is None:
        return {"ip_address": None, "user_agent": ""}
    return {
        "ip_address": request.META.get("REMOTE_ADDR") or None,
        "user_agent": request.META.get("HTTP_USER_AGENT", "")[:240],
    }


def record_acceptance(*, company, user=None, kind, booking=None, request=None):
    metadata = _request_metadata(request)
    if user is not None:
        acceptance, _ = LegalAcceptance.objects.get_or_create(
            company=company, user=user, kind=kind,
            terms_version=LEGAL_TERMS_VERSION,
            privacy_version=LEGAL_PRIVACY_VERSION,
            defaults={**metadata, "booking": booking},
        )
        return acceptance
    return LegalAcceptance.objects.create(
        company=company, user=None, kind=kind, booking=booking,
        terms_version=LEGAL_TERMS_VERSION, privacy_version=LEGAL_PRIVACY_VERSION,
        **metadata,
    )


def acceptance_status(*, company, user):
    acceptance = (
        LegalAcceptance.objects.filter(
            company=company, user=user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
            terms_version=LEGAL_TERMS_VERSION, privacy_version=LEGAL_PRIVACY_VERSION,
        ).order_by("-accepted_at").first()
    )
    return {
        "accepted": acceptance is not None,
        "terms_version": LEGAL_TERMS_VERSION,
        "privacy_version": LEGAL_PRIVACY_VERSION,
        "accepted_at": acceptance.accepted_at.isoformat() if acceptance else None,
        "links": legal_links(),
    }
