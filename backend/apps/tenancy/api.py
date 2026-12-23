from django.db import transaction
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from .authentication import resolve_tenant
from .models import Company
from .permissions import (
    HasTenantContext,
    HasTenantPermission,
    denied_branch_ids,
    exclude_branches,
)


class BranchScopedMixin:
    """Hide rows of branches where the member has an explicit deny.

    ``branch_scope_fields`` lists the lookups that reach the row's branch id.
    """

    branch_scope_fields = ()

    def get_denied_branch_ids(self):
        membership = self.request.user.memberships.filter(
            company=self.get_tenant(), active=True,
        ).first()
        return denied_branch_ids(membership, self.get_required_tenant_permission())

    def restrict_to_allowed_branches(self, queryset, fields=None):
        fields = fields or self.branch_scope_fields
        if not fields:
            return queryset
        return exclude_branches(queryset, self.get_denied_branch_ids(), fields)


class TenantModelViewSet(BranchScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped CRUD with per-action permissions, audit trail and soft delete."""

    permission_classes = [permissions.IsAuthenticated, HasTenantContext, HasTenantPermission]
    permission_map = {}
    audit_name = None
    soft_delete = False
    plan_limit_feature = None

    def get_required_tenant_permission(self):
        return self.permission_map.get(self.action)

    def get_tenant(self):
        tenant = getattr(self.request, "tenant", None)
        if tenant is None:
            tenant = resolve_tenant(self.request, self.request.user)
        if tenant is None:
            raise PermissionDenied("Selecciona una empresa.")
        return tenant

    def get_queryset(self):
        return self.restrict_to_allowed_branches(self.queryset_for_tenant(self.get_tenant()))

    def queryset_for_tenant(self, tenant):
        return self.queryset.filter(company=tenant)

    def perform_create(self, serializer):
        tenant = self.get_tenant()
        with transaction.atomic():
            if self.plan_limit_feature:
                Company.objects.select_for_update().get(pk=tenant.pk)
                from apps.billing.gating import enforce_plan_limit
                enforce_plan_limit(tenant, self.plan_limit_feature, self.get_limit_count(tenant))
            instance = serializer.save(company=tenant)
            self._audit("created", instance)

    def get_limit_count(self, tenant):
        return self.queryset_for_tenant(tenant).count()

    def perform_update(self, serializer):
        with transaction.atomic():
            current = serializer.instance
            # Only models with a plan limit are guaranteed to have an ``active`` field.
            reactivates = (
                self.plan_limit_feature
                and not current.active
                and serializer.validated_data.get("active", False)
            )
            if reactivates:
                tenant = self.get_tenant()
                Company.objects.select_for_update().get(pk=tenant.pk)
                from apps.billing.gating import enforce_plan_limit
                enforce_plan_limit(tenant, self.plan_limit_feature, self.get_limit_count(tenant))
            instance = serializer.save()
            self._audit("updated", instance)

    def bulk_update_active(self, ids, active):
        tenant = self.get_tenant()
        with transaction.atomic():
            Company.objects.select_for_update().get(pk=tenant.pk)
            model = self.queryset_for_tenant(tenant).model
            instances = list(self.restrict_to_allowed_branches(
                model.objects.filter(company=tenant, pk__in=ids),
            ))
            if len(instances) != len(ids):
                raise NotFound("Uno o más registros no existen en la empresa activa.")

            activating = sum(1 for instance in instances if active and not instance.active)
            if self.plan_limit_feature and activating:
                from apps.billing.gating import enforce_plan_limit
                enforce_plan_limit(
                    tenant, self.plan_limit_feature, self.get_limit_count(tenant),
                    additional=activating,
                )

            updated = 0
            for instance in instances:
                if instance.active == active:
                    continue
                instance.active = active
                instance.save(update_fields=["active", "updated_at"])
                self._audit("updated", instance)
                updated += 1
        return {"updated": updated, "active": active}

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if self.soft_delete:
            instance.active = False
            instance.save(update_fields=["active", "updated_at"])
            self._audit("deactivated", instance)
        else:
            self._audit("deleted", instance)
            instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _audit(self, action, instance):
        if not self.audit_name:
            return
        from apps.audit.services import record_event
        record_event(company=self.get_tenant(), actor=self.request.user,
                     action=f"{self.audit_name}.{action}", instance=instance)
