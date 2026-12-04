from datetime import date, datetime
from typing import Any

from app.repositories.interfaces import EditorialMetadataRepository
from app.schemas.metrics import (
    ArticleMetricsOut,
    ArticleSummaryOut,
    BlogOverviewOut,
    DashboardOverviewOut,
    EditorialCategoryOut,
    EnrichedArticleMetricsOut,
    EnrichedArticleSummaryOut,
    EnrichedOrganicSearchReportOut,
    EnrichedSearchPageMetricOut,
    OrganicSearchReportOut,
    SearchConsoleIngestResultOut,
    SearchConsoleRowIn,
    SearchConsoleSyncResultOut,
)
from app.services.ports.metrics_provider import MetricsProvider, MetricsUnavailableError


class MetricsService:
    """Orquesta consultas/mutaciones hacia metrics-api y enriquece slugs con metadatos de PostgreSQL."""

    def __init__(
        self,
        metrics_provider: MetricsProvider,
        editorial_repo: EditorialMetadataRepository,
        metrics_enabled: bool = True,
    ):
        self.metrics_provider = metrics_provider
        self.editorial_repo = editorial_repo
        self.metrics_enabled = metrics_enabled

    def _ensure_enabled(self) -> None:
        if not self.metrics_enabled:
            raise MetricsUnavailableError(
                "El módulo de métricas está deshabilitado en la configuración del servidor."
            )

    async def _fetch_metadata_map(self, slugs: list[str | None]) -> dict[str, dict[str, Any]]:
        unique_slugs = list(dict.fromkeys(slug for slug in slugs if slug))
        if not unique_slugs:
            return {}
        rows = await self.editorial_repo.get_metadata_by_slugs(unique_slugs)
        return {row["slug"]: row for row in rows if row.get("slug")}

    @staticmethod
    def _build_editorial_fields(
        slug: str | None,
        metadata_map: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        if slug and slug in metadata_map:
            row = metadata_map[slug]
            category = None
            if row.get("category_name") and row.get("category_slug"):
                category = EditorialCategoryOut(
                    category_id=row.get("category_id"),
                    name=row["category_name"],
                    slug=row["category_slug"],
                )
            return {
                "post_id": row.get("publication_id"),
                "title": row.get("title"),
                "category": category,
                "published_at": row.get("published_at"),
                "status": row.get("status"),
            }
        return {
            "post_id": None,
            "title": slug,
            "category": None,
            "published_at": None,
            "status": None,
        }

    async def _enrich_article_summaries(
        self,
        articles: list[ArticleSummaryOut],
    ) -> list[EnrichedArticleSummaryOut]:
        metadata_map = await self._fetch_metadata_map([article.slug for article in articles])
        enriched: list[EnrichedArticleSummaryOut] = []
        for article in articles:
            editorial = self._build_editorial_fields(article.slug, metadata_map)
            enriched.append(
                EnrichedArticleSummaryOut(
                    **article.model_dump(),
                    **editorial,
                )
            )
        return enriched

    async def get_overview(
        self,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
        top_limit: int = 10,
        sort_by: str = "PAGEVIEWS",
    ) -> DashboardOverviewOut:
        self._ensure_enabled()
        overview, top_articles = await self.metrics_provider.get_dashboard_overview(
            from_date=from_date,
            to_date=to_date,
            granularity=granularity,
            sort_by=sort_by,
            limit=top_limit,
            site="BLOG",
        )
        enriched_articles = await self._enrich_article_summaries(top_articles)
        return DashboardOverviewOut(
            overview=overview,
            top_articles=enriched_articles,
        )

    async def get_blog_overview(
        self,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
        site: str = "BLOG",
    ) -> BlogOverviewOut:
        self._ensure_enabled()
        return await self.metrics_provider.get_blog_overview(
            from_date=from_date,
            to_date=to_date,
            granularity=granularity,
            site=site,
        )

    async def get_top_articles(
        self,
        from_date: datetime,
        to_date: datetime,
        sort_by: str = "PAGEVIEWS",
        limit: int = 10,
    ) -> list[EnrichedArticleSummaryOut]:
        self._ensure_enabled()
        articles = await self.metrics_provider.get_top_articles(
            from_date=from_date,
            to_date=to_date,
            sort_by=sort_by,
            limit=limit,
        )
        return await self._enrich_article_summaries(articles)

    async def get_article_metrics(
        self,
        slug: str,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
    ) -> EnrichedArticleMetricsOut:
        self._ensure_enabled()
        metrics: ArticleMetricsOut = await self.metrics_provider.get_article_metrics(
            slug=slug,
            from_date=from_date,
            to_date=to_date,
            granularity=granularity,
        )
        metadata_map = await self._fetch_metadata_map([metrics.slug])
        editorial = self._build_editorial_fields(metrics.slug, metadata_map)
        return EnrichedArticleMetricsOut(
            **metrics.model_dump(),
            **editorial,
        )

    async def get_organic_search_overview(
        self,
        from_date: date,
        to_date: date,
        slug: str | None = None,
        limit: int = 20,
        site: str = "BLOG",
    ) -> EnrichedOrganicSearchReportOut | OrganicSearchReportOut:
        self._ensure_enabled()
        report = await self.metrics_provider.get_organic_search_overview(
            from_date=from_date,
            to_date=to_date,
            slug=slug,
            limit=limit,
            site=site,
        )
        if site != "BLOG":
            return report
        metadata_map = await self._fetch_metadata_map([page.slug for page in report.top_pages])
        enriched_pages = [
            EnrichedSearchPageMetricOut(
                **page.model_dump(),
                **self._build_editorial_fields(page.slug, metadata_map),
            )
            for page in report.top_pages
        ]
        return EnrichedOrganicSearchReportOut(
            from_date=report.from_date,
            to_date=report.to_date,
            total_clicks=report.total_clicks,
            total_impressions=report.total_impressions,
            ctr=report.ctr,
            avg_position=report.avg_position,
            top_queries=report.top_queries,
            top_pages=enriched_pages,
            last_synced_at=report.last_synced_at,
        )

    async def ingest_search_console_metrics(
        self,
        rows: list[SearchConsoleRowIn],
        site: str = "BLOG",
    ) -> SearchConsoleIngestResultOut:
        self._ensure_enabled()
        return await self.metrics_provider.ingest_search_console_metrics(rows, site=site)

    async def sync_search_console(
        self,
        from_date: date,
        to_date: date,
        site: str = "BLOG",
    ) -> SearchConsoleSyncResultOut:
        self._ensure_enabled()
        return await self.metrics_provider.sync_search_console(
            from_date=from_date,
            to_date=to_date,
            site=site,
        )
