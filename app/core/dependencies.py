from fastapi import Depends, Request
import asyncpg

from app.core.database import PgTransactionManager, get_db_connection
from app.controllers.core_controllers import CoreController
from app.repositories.admin_repository import PgAdminRepository
from app.repositories.category_repository import PgCategoryRepository
from app.repositories.template_repository import PgTemplateRepository
from app.repositories.draft_repository import PgDraftRepository
from app.repositories.landing_repository import PgLandingRepository
from app.repositories.publication_repository import PgPublicationRepository
from app.services.core_services import (
    AuthService,
    CategoryService,
    TemplateService,
    ContentService,
)
from app.services.landing_service import LandingService
from app.services.metrics_service import MetricsService
from app.services.ports.google_auth import GoogleTokenVerifier
from app.services.ports.metrics_provider import MetricsProvider
from app.services.ports.site_builder import SiteBuilder


def get_site_builder(request: Request) -> SiteBuilder:
    return request.app.state.site_builder


def get_google_verifier(request: Request) -> GoogleTokenVerifier | None:
    return getattr(request.app.state, "google_verifier", None)


def get_metrics_provider(request: Request) -> MetricsProvider:
    return request.app.state.metrics_provider


def get_metrics_enabled(request: Request) -> bool:
    return bool(getattr(request.app.state, "metrics_enabled", True))


def get_metrics_service(
    conn: asyncpg.Connection = Depends(get_db_connection),
    metrics_provider: MetricsProvider = Depends(get_metrics_provider),
    metrics_enabled: bool = Depends(get_metrics_enabled),
) -> MetricsService:
    pub_repo = PgPublicationRepository(conn)
    return MetricsService(
        metrics_provider=metrics_provider,
        editorial_repo=pub_repo,
        metrics_enabled=metrics_enabled,
    )


def get_landing_service(
    conn: asyncpg.Connection = Depends(get_db_connection),
    site_builder: SiteBuilder = Depends(get_site_builder),
) -> LandingService:
    landing_repo = PgLandingRepository(conn)
    tx_manager = PgTransactionManager(conn)
    return LandingService(
        landing_repo=landing_repo,
        site_builder=site_builder,
        tx_manager=tx_manager,
    )


def get_controller(
    conn: asyncpg.Connection = Depends(get_db_connection),
    site_builder: SiteBuilder = Depends(get_site_builder),
    google_verifier: GoogleTokenVerifier | None = Depends(get_google_verifier),
) -> CoreController:
    admin_repo = PgAdminRepository(conn)
    cat_repo = PgCategoryRepository(conn)
    tpl_repo = PgTemplateRepository(conn)
    draft_repo = PgDraftRepository(conn)
    pub_repo = PgPublicationRepository(conn)
    tx_manager = PgTransactionManager(conn)

    return CoreController(
        auth_service=AuthService(admin_repo, google_verifier=google_verifier),
        category_service=CategoryService(cat_repo, draft_repo, pub_repo),
        template_service=TemplateService(tpl_repo, draft_repo, pub_repo),
        content_service=ContentService(
            draft_repo=draft_repo,
            pub_repo=pub_repo,
            category_repo=cat_repo,
            template_repo=tpl_repo,
            admin_repo=admin_repo,
            site_builder=site_builder,
            tx_manager=tx_manager,
        ),
    )
