from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import (
    get_app_env,
    get_cors_origins,
    get_enable_docs,
    load_settings,
)
from app.core.database import db_manager
from app.core.exceptions import (
    AppError,
    app_error_handler,
    builder_not_found_error_handler,
    builder_rejected_error_handler,
    builder_unavailable_error_handler,
    metrics_auth_error_handler,
    metrics_gsc_not_configured_error_handler,
    metrics_gsc_sync_error_handler,
    metrics_invalid_date_range_error_handler,
    metrics_unavailable_error_handler,
    metrics_upstream_error_handler,
    validation_error_handler,
)
from app.core.security import configure_jwt
from app.integrations.builder.http_site_builder import HttpSiteBuilder
from app.integrations.google.token_verifier import HttpGoogleTokenVerifier
from app.integrations.metrics.graphql_client import HttpxMetricsProvider
from app.routes.admin_metrics_routes import router as admin_metrics_router
from app.routes.landing_metrics_routes import router as landing_metrics_router
from app.routes.landing_routes import router as landing_router
from app.routes.v1_routes import router as v1_router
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    configure_jwt(
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        access_expire_minutes=settings.jwt_access_token_expire_minutes,
        refresh_expire_days=settings.jwt_refresh_token_expire_days,
    )
    site_builder = HttpSiteBuilder(
        base_url=settings.builder_base_url,
        timeout_seconds=settings.builder_timeout_seconds,
    )
    google_verifier = HttpGoogleTokenVerifier(client_id=settings.google_client_id)
    metrics_provider = HttpxMetricsProvider(
        url=settings.metrics_api_url,
        api_key=settings.metrics_api_key,
        timeout_seconds=settings.metrics_api_timeout_seconds,
    )
    app.state.settings = settings
    app.state.site_builder = site_builder
    app.state.google_verifier = google_verifier
    app.state.metrics_provider = metrics_provider
    app.state.metrics_enabled = settings.metrics_enabled
    app.state.public_api_base_url = settings.public_api_base_url
    app.state.public_site_url = settings.public_site_url
    await db_manager.connect(settings.database_url)
    try:
        yield
    finally:
        await metrics_provider.close()
        await google_verifier.close()
        await site_builder.close()
        await db_manager.disconnect()


_enable_docs = get_enable_docs()
_cors_origins = get_cors_origins()

app = FastAPI(
    title="JAZCREAM CMS - Core API",
    version="1.0.0",
    description="API Core del CMS Headless JAZCREAM (Persistencia, Administración y Publicación)",
    lifespan=lifespan,
    docs_url="/docs" if _enable_docs else None,
    redoc_url="/redoc" if _enable_docs else None,
    openapi_url="/openapi.json" if _enable_docs else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(BuilderUnavailableError, builder_unavailable_error_handler)
app.add_exception_handler(BuilderRejectedError, builder_rejected_error_handler)
app.add_exception_handler(BuilderNotFoundError, builder_not_found_error_handler)
app.add_exception_handler(MetricsUnavailableError, metrics_unavailable_error_handler)
app.add_exception_handler(MetricsAuthError, metrics_auth_error_handler)
app.add_exception_handler(MetricsInvalidDateRangeError, metrics_invalid_date_range_error_handler)
app.add_exception_handler(MetricsGscNotConfiguredError, metrics_gsc_not_configured_error_handler)
app.add_exception_handler(MetricsGscSyncError, metrics_gsc_sync_error_handler)
app.add_exception_handler(MetricsUpstreamError, metrics_upstream_error_handler)


@app.get("/health", tags=["Sistema"])
async def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "jazcream-core-api",
        "env": get_app_env(),
    }


app.include_router(v1_router)
app.include_router(admin_metrics_router)
app.include_router(landing_router)
app.include_router(landing_metrics_router)
