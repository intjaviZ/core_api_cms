from datetime import date, datetime
from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_metrics_service
from app.core.security import get_current_admin_id
from app.schemas.metrics import (
    BlogOverviewOut,
    MetricsGranularity,
    OrganicSearchReportOut,
    SearchConsoleImportIn,
    SearchConsoleIngestResultOut,
    SearchConsoleSyncIn,
    SearchConsoleSyncResultOut,
)
from app.services.metrics_service import MetricsService

router = APIRouter(
    prefix="/api/v1/admin/landing/metrics",
    tags=["Métricas Landing Admin"],
)


@router.get("/overview", response_model=BlogOverviewOut)
async def get_landing_metrics_overview(
    from_date: datetime = Query(...),
    to_date: datetime = Query(...),
    granularity: MetricsGranularity = Query(MetricsGranularity.DAY),
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> BlogOverviewOut:
    return await service.get_blog_overview(
        from_date=from_date,
        to_date=to_date,
        granularity=granularity.value,
        site="LANDING",
    )


@router.get("/search-console", response_model=OrganicSearchReportOut)
async def get_landing_search_console_metrics(
    from_date: date = Query(...),
    to_date: date = Query(...),
    slug: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> OrganicSearchReportOut:
    return await service.get_organic_search_overview(
        from_date=from_date,
        to_date=to_date,
        slug=slug,
        limit=limit,
        site="LANDING",
    )


@router.post("/search-console/import", response_model=SearchConsoleIngestResultOut)
async def import_landing_search_console_metrics(
    payload: SearchConsoleImportIn,
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> SearchConsoleIngestResultOut:
    return await service.ingest_search_console_metrics(
        payload.rows,
        site="LANDING",
    )


@router.post("/search-console/sync", response_model=SearchConsoleSyncResultOut)
async def sync_landing_search_console_metrics(
    payload: SearchConsoleSyncIn,
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> SearchConsoleSyncResultOut:
    return await service.sync_search_console(
        from_date=payload.from_date,
        to_date=payload.to_date,
        site="LANDING",
    )
