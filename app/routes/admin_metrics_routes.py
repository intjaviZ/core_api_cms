from datetime import date, datetime
from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_metrics_service
from app.core.security import get_current_admin_id
from app.schemas.metrics import (
    ArticleSortBy,
    DashboardOverviewOut,
    EnrichedArticleMetricsOut,
    EnrichedArticleSummaryOut,
    EnrichedOrganicSearchReportOut,
    MetricsGranularity,
    SearchConsoleImportIn,
    SearchConsoleIngestResultOut,
    SearchConsoleSyncIn,
    SearchConsoleSyncResultOut,
)
from app.services.metrics_service import MetricsService

router = APIRouter(prefix="/api/v1/admin/metrics", tags=["Métricas Admin"])


@router.get("/overview", response_model=DashboardOverviewOut)
async def get_metrics_overview(
    from_date: datetime = Query(...),
    to_date: datetime = Query(...),
    granularity: MetricsGranularity = Query(MetricsGranularity.DAY),
    top_limit: int = Query(10, ge=1, le=100),
    sort_by: ArticleSortBy = Query(ArticleSortBy.PAGEVIEWS),
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> DashboardOverviewOut:
    return await service.get_overview(
        from_date=from_date,
        to_date=to_date,
        granularity=granularity.value,
        top_limit=top_limit,
        sort_by=sort_by.value,
    )


@router.get("/articles/top", response_model=list[EnrichedArticleSummaryOut])
async def get_top_articles_metrics(
    from_date: datetime = Query(...),
    to_date: datetime = Query(...),
    sort_by: ArticleSortBy = Query(ArticleSortBy.PAGEVIEWS),
    limit: int = Query(10, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> list[EnrichedArticleSummaryOut]:
    return await service.get_top_articles(
        from_date=from_date,
        to_date=to_date,
        sort_by=sort_by.value,
        limit=limit,
    )


@router.get("/articles/{slug}", response_model=EnrichedArticleMetricsOut)
async def get_article_metrics_detail(
    slug: str,
    from_date: datetime = Query(...),
    to_date: datetime = Query(...),
    granularity: MetricsGranularity = Query(MetricsGranularity.DAY),
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> EnrichedArticleMetricsOut:
    return await service.get_article_metrics(
        slug=slug,
        from_date=from_date,
        to_date=to_date,
        granularity=granularity.value,
    )


@router.get("/search-console", response_model=EnrichedOrganicSearchReportOut)
async def get_search_console_metrics(
    from_date: date = Query(...),
    to_date: date = Query(...),
    slug: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> EnrichedOrganicSearchReportOut:
    return await service.get_organic_search_overview(
        from_date=from_date,
        to_date=to_date,
        slug=slug,
        limit=limit,
    )


@router.post("/search-console/import", response_model=SearchConsoleIngestResultOut)
async def import_search_console_metrics(
    payload: SearchConsoleImportIn,
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> SearchConsoleIngestResultOut:
    return await service.ingest_search_console_metrics(payload.rows)


@router.post("/search-console/sync", response_model=SearchConsoleSyncResultOut)
async def sync_search_console_metrics(
    payload: SearchConsoleSyncIn,
    _: int = Depends(get_current_admin_id),
    service: MetricsService = Depends(get_metrics_service),
) -> SearchConsoleSyncResultOut:
    return await service.sync_search_console(
        from_date=payload.from_date,
        to_date=payload.to_date,
    )
