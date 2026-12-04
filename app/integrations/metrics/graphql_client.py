from datetime import date, datetime, timezone
import logging
import time
from typing import Any
import httpx
from pydantic import ValidationError

from app.schemas.metrics import (
    ArticleMetricsOut,
    ArticleOrganicSearchOut,
    ArticleSummaryOut,
    AudienceSummaryOut,
    BlogOverviewOut,
    DimensionCountOut,
    EngagementSummaryOut,
    OrganicSearchReportOut,
    ScrollBucketsOut,
    SearchConsoleIngestResultOut,
    SearchConsoleRowIn,
    SearchConsoleSyncResultOut,
    SearchPageMetricOut,
    SearchQueryMetricOut,
    TimeSeriesPointOut,
)
from app.services.ports.metrics_provider import (
    MetricsAuthError,
    MetricsGscNotConfiguredError,
    MetricsGscSyncError,
    MetricsInvalidDateRangeError,
    MetricsUnavailableError,
    MetricsUpstreamError,
)

logger = logging.getLogger(__name__)

DASHBOARD_OVERVIEW_QUERY = """
query DashboardResumen(
  $from: DateTime!,
  $to: DateTime!,
  $granularity: Granularity = DAY,
  $sortBy: ArticleSortBy = PAGEVIEWS,
  $limit: Int = 10,
  $site: SiteScope = BLOG
) {
  blogOverview(fromDate: $from, toDate: $to, granularity: $granularity, site: $site) {
    fromDate
    toDate
    granularity
    audience {
      pageviews
      sessions
      uniqueVisitors
      newVisitors
      returningVisitors
      returningRate
    }
    engagement {
      engagedSessions
      engagementRate
      bounceRate
      avgEngagementTimeSec
      avgScrollDepthPct
      readCompletionRate
      scrollDistribution {
        pct0To25
        pct25To50
        pct50To75
        pct75To100
      }
    }
    byTrafficSource { key count percentage }
    byDevice { key count percentage }
    topReferrers { key count percentage }
    series { bucket pageviews sessions uniqueVisitors engagedSessions }
  }
  topArticles(fromDate: $from, toDate: $to, sortBy: $sortBy, limit: $limit) {
    slug
    path
    pageviews
    sessions
    uniqueVisitors
    returningVisitors
    avgEngagementTimeSec
    avgScrollDepthPct
    readCompletionRate
    bounceRate
    organicClicks
    organicImpressions
    organicCtr
  }
}
""".strip()

BLOG_OVERVIEW_QUERY = """
query BlogOverview(
  $from: DateTime!,
  $to: DateTime!,
  $granularity: Granularity = DAY,
  $site: SiteScope = BLOG
) {
  blogOverview(fromDate: $from, toDate: $to, granularity: $granularity, site: $site) {
    fromDate
    toDate
    granularity
    audience {
      pageviews
      sessions
      uniqueVisitors
      newVisitors
      returningVisitors
      returningRate
    }
    engagement {
      engagedSessions
      engagementRate
      bounceRate
      avgEngagementTimeSec
      avgScrollDepthPct
      readCompletionRate
      scrollDistribution {
        pct0To25
        pct25To50
        pct50To75
        pct75To100
      }
    }
    byTrafficSource { key count percentage }
    byDevice { key count percentage }
    topReferrers { key count percentage }
    series { bucket pageviews sessions uniqueVisitors engagedSessions }
  }
}
""".strip()

TOP_ARTICLES_QUERY = """
query TopArticles(
  $from: DateTime!,
  $to: DateTime!,
  $sortBy: ArticleSortBy = PAGEVIEWS,
  $limit: Int = 10
) {
  topArticles(fromDate: $from, toDate: $to, sortBy: $sortBy, limit: $limit) {
    slug
    path
    pageviews
    sessions
    uniqueVisitors
    returningVisitors
    avgEngagementTimeSec
    avgScrollDepthPct
    readCompletionRate
    bounceRate
    organicClicks
    organicImpressions
    organicCtr
  }
}
""".strip()

ARTICLE_DETAIL_QUERY = """
query ArticleDetail(
  $slug: String!,
  $from: DateTime!,
  $to: DateTime!,
  $granularity: Granularity = DAY
) {
  articleMetrics(slug: $slug, fromDate: $from, toDate: $to, granularity: $granularity) {
    slug
    path
    fromDate
    toDate
    granularity
    audience {
      pageviews
      sessions
      uniqueVisitors
      newVisitors
      returningVisitors
      returningRate
    }
    engagement {
      engagedSessions
      engagementRate
      bounceRate
      avgEngagementTimeSec
      avgScrollDepthPct
      readCompletionRate
      scrollDistribution {
        pct0To25
        pct25To50
        pct50To75
        pct75To100
      }
    }
    byTrafficSource { key count percentage }
    byDevice { key count percentage }
    topReferrers { key count percentage }
    series { bucket pageviews sessions uniqueVisitors engagedSessions }
    organicSearch {
      fromDate
      toDate
      totalClicks
      totalImpressions
      ctr
      avgPosition
      topQueries { query clicks impressions ctr avgPosition }
      lastSyncedAt
    }
  }
}
""".strip()

ORGANIC_SEARCH_QUERY = """
query OrganicSearch(
  $from: Date!,
  $to: Date!,
  $slug: String,
  $limit: Int = 20,
  $site: SiteScope = BLOG
) {
  organicSearchOverview(fromDate: $from, toDate: $to, slug: $slug, limit: $limit, site: $site) {
    fromDate
    toDate
    totalClicks
    totalImpressions
    ctr
    avgPosition
    topQueries { query clicks impressions ctr avgPosition }
    topPages { slug pagePath clicks impressions ctr avgPosition }
    lastSyncedAt
  }
}
""".strip()

INGEST_GSC_MUTATION = """
mutation IngestGSC($input: SearchConsoleBatchInput!, $site: SiteScope = BLOG) {
  ingestSearchConsoleMetrics(input: $input, site: $site) {
    upserted
    rejected
  }
}
""".strip()

SYNC_GSC_MUTATION = """
mutation SyncGSC($from: Date!, $to: Date!, $site: SiteScope = BLOG) {
  syncSearchConsole(fromDate: $from, toDate: $to, site: $site) {
    syncedRows
    fromDate
    toDate
    source
  }
}
""".strip()


def _format_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _format_date(value: date) -> str:
    return value.isoformat()


def _map_audience(raw: dict[str, Any]) -> AudienceSummaryOut:
    return AudienceSummaryOut(
        pageviews=raw["pageviews"],
        sessions=raw["sessions"],
        unique_visitors=raw["uniqueVisitors"],
        new_visitors=raw["newVisitors"],
        returning_visitors=raw["returningVisitors"],
        returning_rate=raw["returningRate"],
    )


def _map_engagement(raw: dict[str, Any]) -> EngagementSummaryOut:
    scroll = raw["scrollDistribution"]
    return EngagementSummaryOut(
        engaged_sessions=raw["engagedSessions"],
        engagement_rate=raw["engagementRate"],
        bounce_rate=raw["bounceRate"],
        avg_engagement_time_sec=raw["avgEngagementTimeSec"],
        avg_scroll_depth_pct=raw["avgScrollDepthPct"],
        read_completion_rate=raw["readCompletionRate"],
        scroll_distribution=ScrollBucketsOut(
            pct_0_to_25=scroll["pct0To25"],
            pct_25_to_50=scroll["pct25To50"],
            pct_50_to_75=scroll["pct50To75"],
            pct_75_to_100=scroll["pct75To100"],
        ),
    )


def _map_dimensions(items: list[dict[str, Any]]) -> list[DimensionCountOut]:
    return [
        DimensionCountOut(
            key=item["key"],
            count=item["count"],
            percentage=item["percentage"],
        )
        for item in items
    ]


def _map_series(items: list[dict[str, Any]]) -> list[TimeSeriesPointOut]:
    return [
        TimeSeriesPointOut(
            bucket=item["bucket"],
            pageviews=item["pageviews"],
            sessions=item["sessions"],
            unique_visitors=item["uniqueVisitors"],
            engaged_sessions=item["engagedSessions"],
        )
        for item in items
    ]


def _map_blog_overview(raw: dict[str, Any]) -> BlogOverviewOut:
    return BlogOverviewOut(
        from_date=raw["fromDate"],
        to_date=raw["toDate"],
        granularity=raw["granularity"],
        audience=_map_audience(raw["audience"]),
        engagement=_map_engagement(raw["engagement"]),
        by_traffic_source=_map_dimensions(raw["byTrafficSource"]),
        by_device=_map_dimensions(raw["byDevice"]),
        top_referrers=_map_dimensions(raw["topReferrers"]),
        series=_map_series(raw["series"]),
    )


def _map_article_summary(raw: dict[str, Any]) -> ArticleSummaryOut:
    return ArticleSummaryOut(
        slug=raw["slug"],
        path=raw["path"],
        pageviews=raw["pageviews"],
        sessions=raw["sessions"],
        unique_visitors=raw["uniqueVisitors"],
        returning_visitors=raw["returningVisitors"],
        avg_engagement_time_sec=raw["avgEngagementTimeSec"],
        avg_scroll_depth_pct=raw["avgScrollDepthPct"],
        read_completion_rate=raw["readCompletionRate"],
        bounce_rate=raw["bounceRate"],
        organic_clicks=raw["organicClicks"],
        organic_impressions=raw["organicImpressions"],
        organic_ctr=raw["organicCtr"],
    )


def _map_search_queries(items: list[dict[str, Any]]) -> list[SearchQueryMetricOut]:
    return [
        SearchQueryMetricOut(
            query=item["query"],
            clicks=item["clicks"],
            impressions=item["impressions"],
            ctr=item["ctr"],
            avg_position=item["avgPosition"],
        )
        for item in items
    ]


def _map_search_pages(items: list[dict[str, Any]]) -> list[SearchPageMetricOut]:
    return [
        SearchPageMetricOut(
            slug=item.get("slug"),
            page_path=item["pagePath"],
            clicks=item["clicks"],
            impressions=item["impressions"],
            ctr=item["ctr"],
            avg_position=item["avgPosition"],
        )
        for item in items
    ]


def _map_article_organic_search(raw: dict[str, Any]) -> ArticleOrganicSearchOut:
    return ArticleOrganicSearchOut(
        from_date=raw["fromDate"],
        to_date=raw["toDate"],
        total_clicks=raw["totalClicks"],
        total_impressions=raw["totalImpressions"],
        ctr=raw["ctr"],
        avg_position=raw["avgPosition"],
        top_queries=_map_search_queries(raw["topQueries"]),
        last_synced_at=raw.get("lastSyncedAt"),
    )


def _map_organic_search_report(raw: dict[str, Any]) -> OrganicSearchReportOut:
    return OrganicSearchReportOut(
        from_date=raw["fromDate"],
        to_date=raw["toDate"],
        total_clicks=raw["totalClicks"],
        total_impressions=raw["totalImpressions"],
        ctr=raw["ctr"],
        avg_position=raw["avgPosition"],
        top_queries=_map_search_queries(raw["topQueries"]),
        top_pages=_map_search_pages(raw["topPages"]),
        last_synced_at=raw.get("lastSyncedAt"),
    )


def _map_article_metrics(raw: dict[str, Any]) -> ArticleMetricsOut:
    return ArticleMetricsOut(
        slug=raw["slug"],
        path=raw["path"],
        from_date=raw["fromDate"],
        to_date=raw["toDate"],
        granularity=raw["granularity"],
        audience=_map_audience(raw["audience"]),
        engagement=_map_engagement(raw["engagement"]),
        by_traffic_source=_map_dimensions(raw["byTrafficSource"]),
        by_device=_map_dimensions(raw["byDevice"]),
        top_referrers=_map_dimensions(raw["topReferrers"]),
        series=_map_series(raw["series"]),
        organic_search=_map_article_organic_search(raw["organicSearch"]),
    )


class HttpxMetricsProvider:
    """Adaptador GraphQL/HTTP para consumir metrics-api usando httpx.AsyncClient reutilizable."""

    def __init__(
        self,
        url: str,
        api_key: str | None,
        timeout_seconds: float = 10.0,
        client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._url = url.strip()
        self._api_key = (api_key or "").strip() or None
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=3.0),
            transport=transport,
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _raise_for_graphql_errors(self, errors: list[Any], operation: str) -> None:
        first = errors[0] if errors and isinstance(errors[0], dict) else {}
        extensions = first.get("extensions") if isinstance(first.get("extensions"), dict) else {}
        code = str(extensions.get("code") or "").strip().upper()
        message = str(first.get("message") or "Error devuelto por metrics-api.")

        if code == "UNAUTHORIZED":
            logger.critical(
                "Error crítico de configuración en metrics-api (%s): X-API-Key rechazada (UNAUTHORIZED).",
                operation,
            )
            raise MetricsAuthError()

        if code == "INVALID_DATE_RANGE":
            raise MetricsInvalidDateRangeError(message)

        if code == "GSC_NOT_CONFIGURED":
            raise MetricsGscNotConfiguredError(message)

        if code == "GSC_SYNC_ERROR":
            logger.error("metrics-api %s devolvió GSC_SYNC_ERROR: %s", operation, message)
            raise MetricsGscSyncError(message)

        logger.error("metrics-api %s devolvió error GraphQL (%s): %s", operation, code or "UNKNOWN", message)
        raise MetricsUpstreamError(message)

    async def _execute_graphql(
        self,
        operation: str,
        query: str,
        variables: dict[str, Any],
    ) -> dict[str, Any]:
        if not self._url or not self._api_key:
            logger.critical(
                "Error crítico de configuración en metrics-api (%s): faltan METRICS_API_URL o METRICS_API_KEY.",
                operation,
            )
            raise MetricsAuthError()

        headers = {
            "X-API-Key": self._api_key,
            "Content-Type": "application/json",
        }
        start = time.perf_counter()
        try:
            response = await self._client.post(
                self._url,
                headers=headers,
                json={"query": query, "variables": variables},
            )
        except httpx.HTTPError as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "metrics-api GraphQL %s -> HTTP_ERROR (%.1f ms): %s",
                operation,
                elapsed_ms,
                exc.__class__.__name__,
            )
            raise MetricsUnavailableError(
                "No se pudo conectar con el servicio de métricas."
            ) from exc

        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "metrics-api GraphQL %s -> %d (%.1f ms)",
            operation,
            response.status_code,
            elapsed_ms,
        )

        if response.status_code == 401:
            logger.critical(
                "Error crítico de configuración en metrics-api (%s): HTTP 401 UNAUTHORIZED (revisar METRICS_API_KEY).",
                operation,
            )
            raise MetricsAuthError()

        if response.status_code >= 500:
            logger.error(
                "metrics-api GraphQL %s devolvió HTTP %d",
                operation,
                response.status_code,
            )
            raise MetricsUnavailableError(
                f"El servicio de métricas respondió con error interno (HTTP {response.status_code})."
            )

        if response.status_code != 200:
            try:
                error_payload = response.json()
            except ValueError:
                error_payload = None
            if isinstance(error_payload, dict) and error_payload.get("errors"):
                self._raise_for_graphql_errors(error_payload["errors"], operation)
            logger.error(
                "metrics-api GraphQL %s devolvió estado HTTP inesperado: %d",
                operation,
                response.status_code,
            )
            raise MetricsUpstreamError(
                f"Respuesta inesperada del servicio de métricas (HTTP {response.status_code})."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            logger.error("metrics-api GraphQL %s devolvió JSON inválido.", operation)
            raise MetricsUpstreamError("Respuesta JSON inválida del servicio de métricas.") from exc

        if not isinstance(payload, dict):
            logger.error("metrics-api GraphQL %s devolvió un cuerpo no estructurado.", operation)
            raise MetricsUpstreamError("Respuesta inválida del servicio de métricas.")

        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            self._raise_for_graphql_errors(errors, operation)

        data = payload.get("data")
        if not isinstance(data, dict):
            logger.error("metrics-api GraphQL %s no incluyó campo 'data'.", operation)
            raise MetricsUpstreamError("Respuesta incompleta del servicio de métricas.")

        return data

    async def get_dashboard_overview(
        self,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
        sort_by: str = "PAGEVIEWS",
        limit: int = 10,
        site: str = "BLOG",
    ) -> tuple[BlogOverviewOut, list[ArticleSummaryOut]]:
        data = await self._execute_graphql(
            operation="DashboardResumen",
            query=DASHBOARD_OVERVIEW_QUERY,
            variables={
                "from": _format_datetime(from_date),
                "to": _format_datetime(to_date),
                "granularity": granularity,
                "sortBy": sort_by,
                "limit": limit,
                "site": site,
            },
        )
        try:
            overview = _map_blog_overview(data["blogOverview"])
            top_articles = [_map_article_summary(item) for item in data["topArticles"]]
            return overview, top_articles
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear DashboardResumen de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en la respuesta de métricas globales.") from exc

    async def get_blog_overview(
        self,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
        site: str = "BLOG",
    ) -> BlogOverviewOut:
        data = await self._execute_graphql(
            operation="BlogOverview",
            query=BLOG_OVERVIEW_QUERY,
            variables={
                "from": _format_datetime(from_date),
                "to": _format_datetime(to_date),
                "granularity": granularity,
                "site": site,
            },
        )
        try:
            return _map_blog_overview(data["blogOverview"])
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear BlogOverview de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en blogOverview.") from exc

    async def get_top_articles(
        self,
        from_date: datetime,
        to_date: datetime,
        sort_by: str = "PAGEVIEWS",
        limit: int = 10,
    ) -> list[ArticleSummaryOut]:
        data = await self._execute_graphql(
            operation="TopArticles",
            query=TOP_ARTICLES_QUERY,
            variables={
                "from": _format_datetime(from_date),
                "to": _format_datetime(to_date),
                "sortBy": sort_by,
                "limit": limit,
            },
        )
        try:
            return [_map_article_summary(item) for item in data["topArticles"]]
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear TopArticles de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en topArticles.") from exc

    async def get_article_metrics(
        self,
        slug: str,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
    ) -> ArticleMetricsOut:
        data = await self._execute_graphql(
            operation="ArticleDetail",
            query=ARTICLE_DETAIL_QUERY,
            variables={
                "slug": slug,
                "from": _format_datetime(from_date),
                "to": _format_datetime(to_date),
                "granularity": granularity,
            },
        )
        try:
            return _map_article_metrics(data["articleMetrics"])
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear ArticleDetail de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en articleMetrics.") from exc

    async def get_organic_search_overview(
        self,
        from_date: date,
        to_date: date,
        slug: str | None = None,
        limit: int = 20,
        site: str = "BLOG",
    ) -> OrganicSearchReportOut:
        data = await self._execute_graphql(
            operation="OrganicSearch",
            query=ORGANIC_SEARCH_QUERY,
            variables={
                "from": _format_date(from_date),
                "to": _format_date(to_date),
                "slug": slug,
                "limit": limit,
                "site": site,
            },
        )
        try:
            return _map_organic_search_report(data["organicSearchOverview"])
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear OrganicSearch de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en organicSearchOverview.") from exc

    async def ingest_search_console_metrics(
        self,
        rows: list[SearchConsoleRowIn],
        site: str = "BLOG",
    ) -> SearchConsoleIngestResultOut:
        gql_rows = [
            {
                "date": _format_date(row.date),
                "pagePath": row.page_path,
                "slug": row.slug,
                "query": row.query,
                "clicks": row.clicks,
                "impressions": row.impressions,
                "position": row.position,
            }
            for row in rows
        ]
        data = await self._execute_graphql(
            operation="IngestGSC",
            query=INGEST_GSC_MUTATION,
            variables={"input": {"rows": gql_rows}, "site": site},
        )
        try:
            raw = data["ingestSearchConsoleMetrics"]
            return SearchConsoleIngestResultOut(
                upserted=raw["upserted"],
                rejected=raw["rejected"],
            )
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear IngestGSC de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en ingestSearchConsoleMetrics.") from exc

    async def sync_search_console(
        self,
        from_date: date,
        to_date: date,
        site: str = "BLOG",
    ) -> SearchConsoleSyncResultOut:
        data = await self._execute_graphql(
            operation="SyncGSC",
            query=SYNC_GSC_MUTATION,
            variables={
                "from": _format_date(from_date),
                "to": _format_date(to_date),
                "site": site,
            },
        )
        try:
            raw = data["syncSearchConsole"]
            return SearchConsoleSyncResultOut(
                synced_rows=raw["syncedRows"],
                from_date=raw["fromDate"],
                to_date=raw["toDate"],
                source=raw["source"],
            )
        except (KeyError, TypeError, ValidationError) as exc:
            logger.error("Error al mapear SyncGSC de metrics-api: %s", exc)
            raise MetricsUpstreamError("Formato inesperado en syncSearchConsole.") from exc
