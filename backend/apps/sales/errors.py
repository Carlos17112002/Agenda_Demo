from rest_framework import status
from rest_framework.exceptions import APIException


class SalesError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La operación comercial no es válida."
    default_code = "sales_conflict"


class InvalidSaleState(SalesError):
    default_detail = "La venta no permite esta acción en su estado actual."
    default_code = "invalid_sale_state"


class InvalidCashState(SalesError):
    default_detail = "La caja no permite esta acción en su estado actual."
    default_code = "invalid_cash_state"


class PackageUnavailable(SalesError):
    default_detail = "El plan no se puede usar en esta cita."
    default_code = "package_unavailable"
