import csv
import io
import zipfile
from datetime import date, datetime

from django.db import IntegrityError, transaction
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record_event
from apps.billing.gating import enforce_plan_limit
from apps.catalog.serializers import ServiceSerializer
from apps.customers.serializers import CustomerSerializer
from apps.tenancy.models import Branch, Company
from apps.tenancy.permissions import HasTenantContext, HasTenantPermission, IsTenantOwner
from apps.tenancy.serializers import BranchSerializer
from apps.workforce.models import WorkerProfile
from apps.workforce.serializers import WorkerProfileSerializer


IMPORT_RESOURCES = {
    "customers": {
        "permission": "customers.write",
        "serializer": CustomerSerializer,
        "required": {"first_name"},
        "allowed": {
            "first_name", "last_name", "email", "phone", "document_id",
            "birth_date", "address", "notes", "tags", "active",
        },
        "limit": None,
        "audit_name": "customer",
    },
    "services": {
        "permission": "catalog.write",
        "serializer": ServiceSerializer,
        "required": {"name", "duration_minutes", "price"},
        "allowed": {
            "name", "duration_minutes", "price", "description",
            "buffer_before_minutes", "buffer_after_minutes", "branch_codes", "active",
        },
        "limit": None,
        "audit_name": "service",
    },
    "workers": {
        "permission": "workforce.write",
        "serializer": WorkerProfileSerializer,
        "required": {"first_name", "branch_codes"},
        "allowed": {
            "first_name", "last_name", "email", "phone", "job_title",
            "color", "branch_codes", "active",
        },
        "limit": "workers",
        "audit_name": "worker",
    },
    "branches": {
        "permission": "branches.manage",
        "serializer": BranchSerializer,
        "required": {"name", "code"},
        "allowed": {"name", "code", "address", "timezone", "active"},
        "limit": "branches",
        "audit_name": "branch",
    },
}
MAX_IMPORT_ROWS = 500
MAX_IMPORT_COLUMNS = 50
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_UNCOMPRESSED_BYTES = 20 * 1024 * 1024


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _normalize_header(value):
    return "_".join(str(value or "").strip().lower().split())


def _read_rows(upload):
    if upload.size > MAX_IMPORT_BYTES:
        raise ValidationError({"file": "El archivo no puede superar 2 MB."})

    filename = (upload.name or "").lower()
    if filename.endswith(".csv"):
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValidationError({"file": "Guarda el CSV con codificación UTF-8."}) from error
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        raw_headers = reader.fieldnames or []
        headers = [_normalize_header(value) for value in raw_headers]
        rows = []
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValidationError({
                    "file": f"La fila {row_number} tiene más columnas que el encabezado.",
                })
            row_values = {
                header: _cell_text(row.get(raw_header))
                for raw_header, header in zip(raw_headers, headers)
            }
            if any(row_values.values()):
                rows.append((row_number, row_values))
                if len(rows) > MAX_IMPORT_ROWS:
                    raise ValidationError({"file": f"El archivo no puede superar {MAX_IMPORT_ROWS} filas."})
    elif filename.endswith(".xlsx"):
        try:
            with zipfile.ZipFile(upload) as archive:
                expanded_size = sum(item.file_size for item in archive.infolist())
        except zipfile.BadZipFile as error:
            raise ValidationError({"file": "No se pudo leer el archivo Excel."}) from error
        if expanded_size > MAX_IMPORT_UNCOMPRESSED_BYTES:
            raise ValidationError({"file": "El contenido descomprimido del Excel supera el máximo permitido."})
        upload.seek(0)
        workbook = None
        try:
            workbook = load_workbook(upload, read_only=True, data_only=True)
            sheet = workbook.active
            row_iter = sheet.iter_rows(values_only=True)
            raw_headers = next(row_iter, None)
            headers = [_normalize_header(value) for value in (raw_headers or [])]
            rows = []
            for row_number, row in enumerate(row_iter, start=2):
                if len(row) > len(headers) and any(value is not None for value in row[len(headers):]):
                    raise ValidationError({
                        "file": f"La fila {row_number} tiene más columnas que el encabezado.",
                    })
                row_values = {
                    header: _cell_text(row[index] if index < len(row) else None)
                    for index, header in enumerate(headers)
                }
                if any(row_values.values()):
                    rows.append((row_number, row_values))
                    if len(rows) > MAX_IMPORT_ROWS:
                        raise ValidationError({"file": f"El archivo no puede superar {MAX_IMPORT_ROWS} filas."})
        except (InvalidFileException, OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            raise ValidationError({"file": "No se pudo leer el archivo Excel."}) from error
        finally:
            if workbook is not None:
                workbook.close()
    else:
        raise ValidationError({"file": "Usa un archivo .csv o .xlsx."})

    if not headers or any(not header for header in headers):
        raise ValidationError({"file": "La primera fila debe contener encabezados válidos."})
    if len(headers) > MAX_IMPORT_COLUMNS:
        raise ValidationError({"file": f"El archivo no puede superar {MAX_IMPORT_COLUMNS} columnas."})
    if len(headers) != len(set(headers)):
        raise ValidationError({"file": "No repitas nombres de columnas en el encabezado."})

    return headers, rows


def _error_messages(value, prefix=""):
    if isinstance(value, dict):
        messages = []
        for key, child in value.items():
            messages.extend(_error_messages(child, f"{prefix}{key}: "))
        return messages
    if isinstance(value, (list, tuple)):
        return [message for child in value for message in _error_messages(child, prefix)]
    return [f"{prefix}{value}"]


def _split_codes(value):
    return [code.strip() for code in value.replace(";", "|").split("|") if code.strip()]


def _row_data(resource, row, branches):
    if resource == "customers":
        data = {
            key: row[key]
            for key in (
                "first_name", "last_name", "email", "phone", "document_id",
                "birth_date", "address", "notes", "active",
            )
            if key in row and row[key] != ""
        }
        if row.get("tags"):
            data["tags"] = _split_codes(row["tags"])
        return data

    if resource == "services":
        data = {
            key: row[key]
            for key in (
                "name", "description", "duration_minutes", "price",
                "buffer_before_minutes", "buffer_after_minutes", "active",
            )
            if key in row and row[key] != ""
        }
    elif resource == "workers":
        data = {
            key: row[key]
            for key in ("first_name", "last_name", "email", "phone", "job_title", "color", "active")
            if key in row and row[key] != ""
        }
    else:
        return {
            key: row[key]
            for key in ("name", "code", "address", "timezone", "active")
            if key in row and row[key] != ""
        }

    codes = _split_codes(row.get("branch_codes", ""))
    if resource == "workers" and not codes:
        raise ValueError("Indica al menos un código de sucursal para el trabajador.")
    if codes:
        branch_map = {branch.code.casefold(): branch for branch in branches}
        unknown = [code for code in codes if code.casefold() not in branch_map]
        if unknown:
            raise ValueError(f"Sucursales desconocidas: {', '.join(unknown)}.")
        if len({code.casefold() for code in codes}) != len(codes):
            raise ValueError("No repitas códigos de sucursal en la misma fila.")
        data["branches"] = [str(branch_map[code.casefold()].id) for code in codes]
    return data


def _resource_serializer(resource, row, request, branches):
    data = _row_data(resource, row, branches)
    serializer_class = IMPORT_RESOURCES[resource]["serializer"]
    return serializer_class(data=data, context={"request": request})


class ImportRowsAbort(Exception):
    def __init__(self, errors):
        self.errors = errors


class TenantDataImportView(APIView):
    parser_classes = [MultiPartParser]
    permission_classes = [
        permissions.IsAuthenticated,
        HasTenantContext,
        HasTenantPermission,
    ]

    def get_required_tenant_permission(self):
        resource = IMPORT_RESOURCES.get(self.kwargs.get("resource"))
        return resource["permission"] if resource else None

    def get_permissions(self):
        permissions_list = super().get_permissions()
        if self.kwargs.get("resource") == "branches":
            permissions_list.append(IsTenantOwner())
        return permissions_list

    def post(self, request, resource):
        config = IMPORT_RESOURCES.get(resource)
        if config is None:
            raise PermissionDenied("Tipo de importación no disponible.")

        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Selecciona un archivo para importar."})

        headers, rows = _read_rows(upload)
        missing = sorted(config["required"] - set(headers))
        if missing:
            return Response({
                "valid": False,
                "row_count": len(rows),
                "created": 0,
                "errors": [{
                    "row": 1,
                    "messages": [f"Faltan columnas requeridas: {', '.join(missing)}."],
                }],
            })
        unknown = sorted(set(headers) - config["allowed"])
        if unknown:
            return Response({
                "valid": False,
                "row_count": len(rows),
                "created": 0,
                "errors": [{
                    "row": 1,
                    "messages": [f"Columnas no reconocidas: {', '.join(unknown)}."],
                }],
            })
        if not rows:
            return Response({
                "valid": False,
                "row_count": 0,
                "created": 0,
                "errors": [{"row": 1, "messages": ["El archivo no contiene filas para importar."]}],
            })

        tenant = getattr(request, "tenant", None)
        if tenant is None:
            from .authentication import resolve_tenant
            tenant = resolve_tenant(request, request.user)
        if tenant is None:
            raise PermissionDenied("Selecciona una empresa.")

        branches = list(Branch.objects.filter(company=tenant, active=True))
        valid_rows = []
        errors = []
        seen = set()
        unique_field = {"branches": "code", "services": "name"}.get(resource)
        for row_number, row in rows:
            if unique_field:
                key = row.get(unique_field, "").casefold()
                if key and key in seen:
                    errors.append({
                        "row": row_number,
                        "messages": [f"El valor de {unique_field} está repetido en el archivo."],
                    })
                    continue
                if key:
                    seen.add(key)
            try:
                serializer = _resource_serializer(resource, row, request, branches)
            except ValueError as error:
                errors.append({"row": row_number, "messages": [str(error)]})
                continue
            if serializer.is_valid():
                valid_rows.append((row_number, row))
            else:
                errors.append({
                    "row": row_number,
                    "messages": _error_messages(serializer.errors),
                })

        if errors:
            return Response({
                "valid": False,
                "row_count": len(rows),
                "created": 0,
                "errors": errors,
            })

        preview = request.query_params.get("preview", "").lower() in {"1", "true", "yes"}
        if preview:
            return Response({
                "valid": True,
                "resource": resource,
                "row_count": len(valid_rows),
                "created": 0,
                "preview": [
                    {"row": row_number, "values": row}
                    for row_number, row in valid_rows[:10]
                ],
                "errors": [],
            })

        try:
            with transaction.atomic():
                locked_tenant = Company.objects.select_for_update().get(pk=tenant.pk)
                if config["limit"]:
                    if resource == "branches":
                        current_count = Branch.objects.filter(company=tenant, active=True).count()
                    else:
                        current_count = WorkerProfile.objects.filter(company=tenant, active=True).count()
                    active_additional = sum(
                        1 for _, row in valid_rows
                        if row.get("active", "").strip().lower() not in {"false", "0", "no"}
                    )
                    enforce_plan_limit(
                        locked_tenant, config["limit"], current_count, additional=active_additional,
                    )

                created = []
                for row_number, row in valid_rows:
                    serializer = _resource_serializer(resource, row, request, branches)
                    if not serializer.is_valid():
                        raise ImportRowsAbort([{
                            "row": row_number,
                            "messages": _error_messages(serializer.errors),
                        }])
                    instance = serializer.save(company=locked_tenant)
                    record_event(
                        company=locked_tenant,
                        actor=request.user,
                        action=f"{config['audit_name']}.created",
                        instance=instance,
                        metadata={"source": "bulk_import", "row": row_number},
                    )
                    created.append(instance)
        except ImportRowsAbort as error:
            return Response({
                "valid": False,
                "row_count": len(rows),
                "created": 0,
                "errors": error.errors,
            })
        except IntegrityError:
            return Response({
                "valid": False,
                "row_count": len(rows),
                "created": 0,
                "errors": [{
                    "row": 0,
                    "messages": ["Los datos cambiaron durante la importación. Revisa duplicados y vuelve a intentarlo."],
                }],
            }, status=status.HTTP_409_CONFLICT)

        return Response({
            "valid": True,
            "resource": resource,
            "row_count": len(valid_rows),
            "created": len(created),
            "errors": [],
        }, status=status.HTTP_201_CREATED)
