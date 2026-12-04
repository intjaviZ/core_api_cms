from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from app.services.ports.metrics_provider import (
    MetricsAuthError,
    MetricsGscNotConfiguredError,
    MetricsGscSyncError,
    MetricsInvalidDateRangeError,
    MetricsUnavailableError,
    MetricsUpstreamError,
)
from app.services.ports.site_builder import (
    BuilderNotFoundError,
    BuilderRejectedError,
    BuilderUnavailableError,
)


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: list | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
    )


_PYDANTIC_ERROR_CODE_MAP = {
    "missing": "required",
    "reserved": "reserved",
    "already_exists": "already_exists",
    "invalid_position": "invalid_position",
    "invalid_format": "invalid_format",
}


def _map_validation_issue(err: dict) -> str:
    err_type = str(err.get("type") or "")
    return _PYDANTIC_ERROR_CODE_MAP.get(err_type, "invalid_format")


async def validation_error_handler(request: Request, exc: RequestValidationError):
    details = [
        {
            "field": ".".join(str(loc) for loc in err["loc"] if loc != "body"),
            "issue": _map_validation_issue(err),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Datos de entrada inválidos",
                "details": details,
            }
        },
    )


async def builder_unavailable_error_handler(request: Request, exc: BuilderUnavailableError):
    return JSONResponse(
        status_code=502,
        content={
            "error": {
                "code": "BAD_GATEWAY",
                "message": "El generador del sitio no respondió. No se aplicó ningún cambio; inténtalo de nuevo.",
                "details": [],
            }
        },
    )


async def builder_rejected_error_handler(request: Request, exc: BuilderRejectedError):
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": exc.message,
                "details": exc.details,
            }
        },
    )


async def builder_not_found_error_handler(request: Request, exc: BuilderNotFoundError):
    return JSONResponse(
        status_code=404,
        content={
            "error": {
                "code": "NOT_FOUND",
                "message": exc.message,
                "details": [],
            }
        },
    )


async def metrics_unavailable_error_handler(request: Request, exc: MetricsUnavailableError):
    return JSONResponse(
        status_code=503,
        content={
            "error": {
                "code": "METRICS_UNAVAILABLE",
                "message": exc.message,
                "details": [],
            }
        },
    )


async def metrics_auth_error_handler(request: Request, exc: MetricsAuthError):
    return JSONResponse(
        status_code=502,
        content={
            "error": {
                "code": "BAD_GATEWAY",
                "message": "No fue posible autenticar la solicitud interna con el servicio de métricas.",
                "details": [],
            }
        },
    )


async def metrics_invalid_date_range_error_handler(
    request: Request, exc: MetricsInvalidDateRangeError
):
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": exc.message,
                "details": [],
            }
        },
    )


async def metrics_gsc_not_configured_error_handler(
    request: Request, exc: MetricsGscNotConfiguredError
):
    return JSONResponse(
        status_code=409,
        content={
            "error": {
                "code": "GSC_NOT_CONFIGURED",
                "message": exc.message,
                "details": [],
            }
        },
    )


async def metrics_gsc_sync_error_handler(request: Request, exc: MetricsGscSyncError):
    return JSONResponse(
        status_code=502,
        content={
            "error": {
                "code": "GSC_SYNC_ERROR",
                "message": exc.message,
                "details": [],
            }
        },
    )


async def metrics_upstream_error_handler(request: Request, exc: MetricsUpstreamError):
    return JSONResponse(
        status_code=502,
        content={
            "error": {
                "code": "BAD_GATEWAY",
                "message": exc.message,
                "details": [],
            }
        },
    )
