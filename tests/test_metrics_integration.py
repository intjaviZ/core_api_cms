from datetime import date, datetime, timedelta, timezone
import json
import logging
import unittest
import httpx
import jwt

from app.core.config import ConfigurationError, load_settings
from app.core.dependencies import get_metrics_service
from app.core.security import ALGORITHM, SECRET_KEY, create_tokens
from app.integrations.metrics.graphql_client import HttpxMetricsProvider
from app.main import app
from app.repositories.publication_repository import PgPublicationRepository
from app.schemas.metrics import SearchConsoleRowIn
from app.services.metrics_service import MetricsService
from app.services.ports.metrics_provider import (
    MetricsAuthError,
    MetricsGscNotConfiguredError,
    MetricsGscSyncError,
    MetricsInvalidDateRangeError,
    MetricsUnavailableError,
)


def _sample_blog_overview_gql() -> dict:
    return {
        "fromDate": "2026-11-01T00:00:00Z",
        "toDate": "2026-12-01T00:00:00Z",
        "granularity": "DAY",
        "audience": {
            "pageviews": 1250,
            "sessions": 820,
            "uniqueVisitors": 610,
            "newVisitors": 410,
            "returningVisitors": 200,
            "returningRate": 32.79,
        },
        "engagement": {
            "engagedSessions": 574,
            "engagementRate": 70.0,
            "bounceRate": 30.0,
            "avgEngagementTimeSec": 84.5,
            "avgScrollDepthPct": 72.4,
            "readCompletionRate": 48.2,
            "scrollDistribution": {
                "pct0To25": 120,
                "pct25To50": 180,
                "pct50To75": 240,
                "pct75To100": 410,
            },
        },
        "byTrafficSource": [
            {"key": "ORGANIC", "count": 480, "percentage": 58.54},
            {"key": "DIRECT", "count": 340, "percentage": 41.46},
        ],
        "byDevice": [
            {"key": "desktop", "count": 500, "percentage": 60.98},
            {"key": "mobile", "count": 320, "percentage": 39.02},
        ],
        "topReferrers": [
            {"key": "google.com", "count": 450, "percentage": 54.88},
        ],
        "series": [
            {
                "bucket": "2026-11-30T00:00:00Z",
                "pageviews": 120,
                "sessions": 85,
                "uniqueVisitors": 70,
                "engagedSessions": 60,
            }
        ],
    }


def _sample_top_articles_gql() -> list[dict]:
    return [
        {
            "slug": "arquitectura-hexagonal",
            "path": "/arquitectura-hexagonal/",
            "pageviews": 640,
            "sessions": 490,
            "uniqueVisitors": 410,
            "returningVisitors": 95,
            "avgEngagementTimeSec": 112.4,
            "avgScrollDepthPct": 81.2,
            "readCompletionRate": 62.5,
            "bounceRate": 21.0,
            "organicClicks": 215,
            "organicImpressions": 3200,
            "organicCtr": 6.72,
        },
        {
            "slug": "articulo-borrado-historico",
            "path": "/articulo-borrado-historico/",
            "pageviews": 180,
            "sessions": 150,
            "uniqueVisitors": 135,
            "returningVisitors": 20,
            "avgEngagementTimeSec": 55.0,
            "avgScrollDepthPct": 60.0,
            "readCompletionRate": 35.0,
            "bounceRate": 40.0,
            "organicClicks": 40,
            "organicImpressions": 900,
            "organicCtr": 4.44,
        },
    ]


def _sample_article_metrics_gql(slug: str = "arquitectura-hexagonal") -> dict:
    base = _sample_blog_overview_gql()
    return {
        "slug": slug,
        "path": f"/{slug}/",
        **base,
        "organicSearch": {
            "fromDate": "2026-11-01",
            "toDate": "2026-12-01",
            "totalClicks": 215,
            "totalImpressions": 3200,
            "ctr": 6.72,
            "avgPosition": 4.1,
            "topQueries": [
                {
                    "query": "arquitectura hexagonal fastapi",
                    "clicks": 110,
                    "impressions": 1500,
                    "ctr": 7.33,
                    "avgPosition": 3.4,
                }
            ],
            "lastSyncedAt": "2026-12-01T06:00:00Z",
        },
    }


def _sample_organic_search_gql() -> dict:
    return {
        "fromDate": "2026-11-01",
        "toDate": "2026-12-01",
        "totalClicks": 320,
        "totalImpressions": 5400,
        "ctr": 5.93,
        "avgPosition": 5.2,
        "topQueries": [
            {
                "query": "arquitectura hexagonal fastapi",
                "clicks": 110,
                "impressions": 1500,
                "ctr": 7.33,
                "avgPosition": 3.4,
            }
        ],
        "topPages": [
            {
                "slug": "arquitectura-hexagonal",
                "pagePath": "/arquitectura-hexagonal/",
                "clicks": 215,
                "impressions": 3200,
                "ctr": 6.72,
                "avgPosition": 4.1,
            },
            {
                "slug": None,
                "pagePath": "/",
                "clicks": 65,
                "impressions": 1300,
                "ctr": 5.0,
                "avgPosition": 7.8,
            },
            {
                "slug": "articulo-borrado-historico",
                "pagePath": "/articulo-borrado-historico/",
                "clicks": 40,
                "impressions": 900,
                "ctr": 4.44,
                "avgPosition": 8.1,
            },
        ],
        "lastSyncedAt": "2026-12-01T06:00:00Z",
    }


class FakeEditorialMetadataRepo:
    def __init__(self, rows: list[dict]):
        self.rows = rows
        self.calls: list[list[str]] = []

    async def get_metadata_by_slugs(self, slugs: list[str]) -> list[dict]:
        self.calls.append(list(slugs))
        slug_set = set(slugs)
        return [row for row in self.rows if row["slug"] in slug_set]


class TestMetricsConfig(unittest.TestCase):
    def test_load_settings_reads_metrics_defaults_and_custom_values(self):
        defaults = load_settings({"BUILDER_BASE_URL": "http://127.0.0.1:8001"})
        self.assertEqual(defaults.metrics_api_url, "http://127.0.0.1:8002/graphql")
        self.assertIsNone(defaults.metrics_api_key)
        self.assertEqual(defaults.metrics_api_timeout_seconds, 10.0)
        self.assertTrue(defaults.metrics_enabled)

        custom = load_settings(
            {
                "BUILDER_BASE_URL": "http://127.0.0.1:8001",
                "METRICS_API_URL": "http://metrics-api:8002/graphql",
                "METRICS_API_KEY": "secret-internal-key",
                "METRICS_API_TIMEOUT_SECONDS": "15.5",
                "METRICS_ENABLED": "false",
            }
        )
        self.assertEqual(custom.metrics_api_url, "http://metrics-api:8002/graphql")
        self.assertEqual(custom.metrics_api_key, "secret-internal-key")
        self.assertEqual(custom.metrics_api_timeout_seconds, 15.5)
        self.assertFalse(custom.metrics_enabled)

    def test_load_settings_validates_invalid_metrics_config(self):
        with self.assertRaises(ConfigurationError):
            load_settings(
                {
                    "BUILDER_BASE_URL": "http://127.0.0.1:8001",
                    "METRICS_API_TIMEOUT_SECONDS": "0",
                }
            )
        with self.assertRaises(ConfigurationError):
            load_settings(
                {
                    "BUILDER_BASE_URL": "http://127.0.0.1:8001",
                    "METRICS_ENABLED": "talvez",
                }
            )
        with self.assertRaises(ConfigurationError):
            load_settings(
                {
                    "BUILDER_BASE_URL": "http://127.0.0.1:8001",
                    "METRICS_API_URL": "   ",
                    "METRICS_ENABLED": "true",
                }
            )


class TestHttpxMetricsProvider(unittest.IsolatedAsyncioTestCase):
    def _make_provider(self, handler, api_key: str | None = "super-secret-key"):
        transport = httpx.MockTransport(handler)
        return HttpxMetricsProvider(
            url="http://metrics-api.test/graphql",
            api_key=api_key,
            timeout_seconds=5.0,
            transport=transport,
        )

    async def test_sends_api_key_and_maps_dashboard_overview_and_top_articles(self):
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["method"] = request.method
            captured["url"] = str(request.url)
            captured["api_key"] = request.headers.get("X-API-Key")
            captured["content_type"] = request.headers.get("Content-Type")
            captured["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "data": {
                        "blogOverview": _sample_blog_overview_gql(),
                        "topArticles": _sample_top_articles_gql(),
                    }
                },
            )

        provider = self._make_provider(handler)
        try:
            overview, top_articles = await provider.get_dashboard_overview(
                from_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
                to_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
                granularity="DAY",
                sort_by="ORGANIC_CLICKS",
                limit=5,
            )
        finally:
            await provider.close()

        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["url"], "http://metrics-api.test/graphql")
        self.assertEqual(captured["api_key"], "super-secret-key")
        self.assertEqual(captured["content_type"], "application/json")
        self.assertIn("DashboardResumen", captured["body"]["query"])
        self.assertEqual(captured["body"]["variables"]["sortBy"], "ORGANIC_CLICKS")
        self.assertEqual(captured["body"]["variables"]["limit"], 5)

        self.assertEqual(overview.audience.pageviews, 1250)
        self.assertEqual(overview.audience.unique_visitors, 610)
        self.assertEqual(overview.engagement.scroll_distribution.pct_75_to_100, 410)
        self.assertEqual(overview.series[0].engaged_sessions, 60)
        self.assertEqual(len(top_articles), 2)
        self.assertEqual(top_articles[0].slug, "arquitectura-hexagonal")
        self.assertEqual(top_articles[0].organic_clicks, 215)

    async def test_maps_article_metrics_organic_search_and_gsc_mutations(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers.get("X-API-Key"), "super-secret-key")
            body = json.loads(request.content.decode("utf-8"))
            query = body["query"]
            if "ArticleDetail" in query:
                return httpx.Response(
                    200,
                    json={"data": {"articleMetrics": _sample_article_metrics_gql("arquitectura-hexagonal")}},
                )
            if "OrganicSearch" in query:
                return httpx.Response(
                    200,
                    json={"data": {"organicSearchOverview": _sample_organic_search_gql()}},
                )
            if "IngestGSC" in query:
                row = body["variables"]["input"]["rows"][0]
                self.assertEqual(row["pagePath"], "/arquitectura-hexagonal/")
                self.assertEqual(row["date"], "2026-12-01")
                return httpx.Response(
                    200,
                    json={"data": {"ingestSearchConsoleMetrics": {"upserted": 1, "rejected": 0}}},
                )
            if "SyncGSC" in query:
                self.assertEqual(body["variables"]["from"], "2026-11-01")
                self.assertEqual(body["variables"]["to"], "2026-12-01")
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "syncSearchConsole": {
                                "syncedRows": 42,
                                "fromDate": "2026-11-01",
                                "toDate": "2026-12-01",
                                "source": "google_search_console",
                            }
                        }
                    },
                )
            raise AssertionError(f"Unexpected query: {query}")

        provider = self._make_provider(handler)
        try:
            article = await provider.get_article_metrics(
                slug="arquitectura-hexagonal",
                from_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
                to_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            )
            self.assertEqual(article.slug, "arquitectura-hexagonal")
            self.assertEqual(article.organic_search.total_clicks, 215)
            self.assertEqual(article.organic_search.top_queries[0].avg_position, 3.4)

            organic = await provider.get_organic_search_overview(
                from_date=date(2026, 11, 1),
                to_date=date(2026, 12, 1),
            )
            self.assertEqual(organic.total_clicks, 320)
            self.assertEqual(len(organic.top_pages), 3)
            self.assertEqual(organic.top_pages[0].page_path, "/arquitectura-hexagonal/")

            ingest = await provider.ingest_search_console_metrics(
                [
                    SearchConsoleRowIn(
                        date=date(2026, 12, 1),
                        page_path="/arquitectura-hexagonal/",
                        slug="arquitectura-hexagonal",
                        query="arquitectura hexagonal",
                        clicks=15,
                        impressions=200,
                        position=3.2,
                    )
                ]
            )
            self.assertEqual(ingest.upserted, 1)
            self.assertEqual(ingest.rejected, 0)

            sync = await provider.sync_search_console(
                from_date=date(2026, 11, 1),
                to_date=date(2026, 12, 1),
            )
            self.assertEqual(sync.synced_rows, 42)
            self.assertEqual(sync.source, "google_search_console")
        finally:
            await provider.close()

    async def test_translates_graphql_and_http_errors_without_leaking_api_key(self):
        cases = [
            (
                "http_401",
                lambda req: httpx.Response(
                    401,
                    json={"errors": [{"message": "Invalid key", "extensions": {"code": "UNAUTHORIZED"}}]},
                ),
                MetricsAuthError,
            ),
            (
                "gql_unauthorized",
                lambda req: httpx.Response(
                    200,
                    json={"errors": [{"message": "Unauthorized", "extensions": {"code": "UNAUTHORIZED"}}]},
                ),
                MetricsAuthError,
            ),
            (
                "invalid_date_range",
                lambda req: httpx.Response(
                    200,
                    json={
                        "errors": [
                            {
                                "message": "fromDate debe ser menor que toDate",
                                "extensions": {"code": "INVALID_DATE_RANGE"},
                            }
                        ]
                    },
                ),
                MetricsInvalidDateRangeError,
            ),
            (
                "gsc_not_configured",
                lambda req: httpx.Response(
                    200,
                    json={
                        "errors": [
                            {
                                "message": "Configura GSC_CREDENTIALS_JSON",
                                "extensions": {"code": "GSC_NOT_CONFIGURED"},
                            }
                        ]
                    },
                ),
                MetricsGscNotConfiguredError,
            ),
            (
                "gsc_sync_error",
                lambda req: httpx.Response(
                    200,
                    json={
                        "errors": [
                            {
                                "message": "Quota exceeded",
                                "extensions": {"code": "GSC_SYNC_ERROR"},
                            }
                        ]
                    },
                ),
                MetricsGscSyncError,
            ),
            (
                "timeout",
                lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout")),
                MetricsUnavailableError,
            ),
            (
                "connect_error",
                lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused")),
                MetricsUnavailableError,
            ),
        ]

        secret = "top-secret-api-key-never-leak"
        for name, handler, expected_exc in cases:
            with self.subTest(case=name):
                provider = self._make_provider(handler, api_key=secret)
                try:
                    with self.assertLogs("app.integrations.metrics.graphql_client", level=logging.INFO) as logs:
                        with self.assertRaises(expected_exc) as ctx:
                            await provider.get_top_articles(
                                from_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
                                to_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
                            )
                    self.assertNotIn(secret, str(ctx.exception))
                    self.assertNotIn(secret, "\n".join(logs.output))
                finally:
                    await provider.close()

    async def test_missing_api_key_raises_metrics_auth_error(self):
        provider = self._make_provider(lambda req: httpx.Response(200, json={"data": {}}), api_key=None)
        try:
            with self.assertRaises(MetricsAuthError):
                await provider.get_top_articles(
                    from_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
                    to_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
                )
        finally:
            await provider.close()


class TestAdminMetricsEndpointsAndEnrichment(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.published_at = datetime(2026, 10, 15, 12, 0, 0, tzinfo=timezone.utc)
        self.editorial_rows = [
            {
                "publication_id": 7,
                "slug": "arquitectura-hexagonal",
                "title": "Arquitectura Hexagonal en FastAPI",
                "status": "PUBLISHED",
                "published_at": self.published_at,
                "category_id": 2,
                "category_name": "Ingeniería",
                "category_slug": "ingenieria",
            }
        ]
        tokens = create_tokens(1, "admin@cms.com")
        self.admin_headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        self.refresh_headers = {"Authorization": f"Bearer {tokens['refresh_token']}"}

        non_admin_jwt = jwt.encode(
            {
                "sub": "99",
                "email": "lector@cms.com",
                "type": "access",
                "role": "reader",
                "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
            },
            SECRET_KEY,
            algorithm=ALGORITHM,
        )
        self.non_admin_headers = {"Authorization": f"Bearer {non_admin_jwt}"}

    def _build_service(self, handler, metrics_enabled: bool = True):
        provider = HttpxMetricsProvider(
            url="http://metrics-api.test/graphql",
            api_key="internal-key",
            transport=httpx.MockTransport(handler),
        )
        editorial_repo = FakeEditorialMetadataRepo(self.editorial_rows)
        service = MetricsService(
            metrics_provider=provider,
            editorial_repo=editorial_repo,
            metrics_enabled=metrics_enabled,
        )
        return service, provider, editorial_repo

    async def test_all_admin_metrics_endpoints_reject_missing_invalid_and_non_admin_jwt(self):
        service, provider, _ = self._build_service(
            lambda req: httpx.Response(200, json={"data": {}})
        )
        app.dependency_overrides[get_metrics_service] = lambda: service

        endpoints = [
            ("GET", "/api/v1/admin/metrics/overview?from_date=2026-11-01T00:00:00Z&to_date=2026-12-01T00:00:00Z", None),
            ("GET", "/api/v1/admin/metrics/articles/top?from_date=2026-11-01T00:00:00Z&to_date=2026-12-01T00:00:00Z", None),
            ("GET", "/api/v1/admin/metrics/articles/arquitectura-hexagonal?from_date=2026-11-01T00:00:00Z&to_date=2026-12-01T00:00:00Z", None),
            ("GET", "/api/v1/admin/metrics/search-console?from_date=2026-11-01&to_date=2026-12-01", None),
            (
                "POST",
                "/api/v1/admin/metrics/search-console/import",
                {
                    "rows": [
                        {
                            "date": "2026-12-01",
                            "page_path": "/arquitectura-hexagonal/",
                            "slug": "arquitectura-hexagonal",
                            "query": "fastapi",
                            "clicks": 5,
                            "impressions": 100,
                            "position": 4.0,
                        }
                    ]
                },
            ),
            (
                "POST",
                "/api/v1/admin/metrics/search-console/sync",
                {"from_date": "2026-11-01", "to_date": "2026-12-01"},
            ),
        ]

        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                for method, path, body in endpoints:
                    with self.subTest(endpoint=f"{method} {path}"):
                        res_missing = await client.request(method, path, json=body)
                        self.assertEqual(res_missing.status_code, 401)
                        self.assertEqual(res_missing.json()["error"]["code"], "UNAUTHORIZED")

                        res_refresh = await client.request(
                            method, path, json=body, headers=self.refresh_headers
                        )
                        self.assertEqual(res_refresh.status_code, 401)

                        res_non_admin = await client.request(
                            method, path, json=body, headers=self.non_admin_headers
                        )
                        self.assertEqual(res_non_admin.status_code, 403)
                        self.assertEqual(res_non_admin.json()["error"]["code"], "FORBIDDEN")
        finally:
            app.dependency_overrides.clear()
            await provider.close()

    async def test_enrichment_merges_postgres_metadata_and_handles_missing_historical_slugs(self):
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            query = body["query"]
            if "DashboardResumen" in query:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "blogOverview": _sample_blog_overview_gql(),
                            "topArticles": _sample_top_articles_gql(),
                        }
                    },
                )
            if "TopArticles" in query:
                return httpx.Response(
                    200,
                    json={"data": {"topArticles": _sample_top_articles_gql()}},
                )
            if "ArticleDetail" in query:
                slug = body["variables"]["slug"]
                return httpx.Response(
                    200,
                    json={"data": {"articleMetrics": _sample_article_metrics_gql(slug)}},
                )
            if "OrganicSearch" in query:
                return httpx.Response(
                    200,
                    json={"data": {"organicSearchOverview": _sample_organic_search_gql()}},
                )
            if "IngestGSC" in query:
                return httpx.Response(
                    200,
                    json={"data": {"ingestSearchConsoleMetrics": {"upserted": 2, "rejected": 0}}},
                )
            if "SyncGSC" in query:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "syncSearchConsole": {
                                "syncedRows": 18,
                                "fromDate": "2026-11-01",
                                "toDate": "2026-12-01",
                                "source": "google_search_console",
                            }
                        }
                    },
                )
            raise AssertionError(f"Unexpected query: {query}")

        service, provider, editorial_repo = self._build_service(handler)
        app.dependency_overrides[get_metrics_service] = lambda: service

        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Overview (blogOverview + topArticles enriched in 1 batch DB query)
                res_overview = await client.get(
                    "/api/v1/admin/metrics/overview",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                        "granularity": "DAY",
                        "top_limit": 10,
                        "sort_by": "PAGEVIEWS",
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_overview.status_code, 200)
                ov_data = res_overview.json()
                self.assertEqual(ov_data["overview"]["audience"]["pageviews"], 1250)
                self.assertEqual(len(ov_data["top_articles"]), 2)

                existing_art = ov_data["top_articles"][0]
                self.assertEqual(existing_art["post_id"], 7)
                self.assertEqual(existing_art["title"], "Arquitectura Hexagonal en FastAPI")
                self.assertEqual(existing_art["category"]["name"], "Ingeniería")
                self.assertEqual(existing_art["category"]["slug"], "ingenieria")
                self.assertEqual(existing_art["status"], "PUBLISHED")

                deleted_art = ov_data["top_articles"][1]
                self.assertIsNone(deleted_art["post_id"])
                self.assertEqual(deleted_art["title"], "articulo-borrado-historico")
                self.assertIsNone(deleted_art["category"])
                self.assertIsNone(deleted_art["status"])

                self.assertEqual(
                    editorial_repo.calls[-1],
                    ["arquitectura-hexagonal", "articulo-borrado-historico"],
                )

                # 2. Top articles endpoint
                res_top = await client.get(
                    "/api/v1/admin/metrics/articles/top",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                        "sort_by": "ORGANIC_CLICKS",
                        "limit": 5,
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_top.status_code, 200)
                top_list = res_top.json()
                self.assertEqual(top_list[0]["title"], "Arquitectura Hexagonal en FastAPI")
                self.assertEqual(top_list[1]["title"], "articulo-borrado-historico")
                self.assertIsNone(top_list[1]["category"])

                # 3. Article detail endpoint
                res_detail = await client.get(
                    "/api/v1/admin/metrics/articles/arquitectura-hexagonal",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_detail.status_code, 200)
                detail_data = res_detail.json()
                self.assertEqual(detail_data["post_id"], 7)
                self.assertEqual(detail_data["title"], "Arquitectura Hexagonal en FastAPI")
                self.assertEqual(detail_data["category"]["slug"], "ingenieria")
                self.assertEqual(detail_data["organic_search"]["total_clicks"], 215)

                # 4. Search console overview endpoint (enriches top_pages including null slug '/')
                res_gsc = await client.get(
                    "/api/v1/admin/metrics/search-console",
                    params={"from_date": "2026-11-01", "to_date": "2026-12-01", "limit": 20},
                    headers=self.admin_headers,
                )
                self.assertEqual(res_gsc.status_code, 200)
                gsc_data = res_gsc.json()
                self.assertEqual(gsc_data["top_pages"][0]["title"], "Arquitectura Hexagonal en FastAPI")
                self.assertEqual(gsc_data["top_pages"][0]["category"]["name"], "Ingeniería")
                self.assertIsNone(gsc_data["top_pages"][1]["slug"])
                self.assertIsNone(gsc_data["top_pages"][1]["title"])
                self.assertIsNone(gsc_data["top_pages"][1]["category"])
                self.assertEqual(gsc_data["top_pages"][2]["title"], "articulo-borrado-historico")
                self.assertIsNone(gsc_data["top_pages"][2]["category"])

                # 5. Search console manual import endpoint
                res_import = await client.post(
                    "/api/v1/admin/metrics/search-console/import",
                    json={
                        "rows": [
                            {
                                "date": "2026-12-01",
                                "page_path": "/arquitectura-hexagonal/",
                                "slug": "arquitectura-hexagonal",
                                "query": "fastapi hexagonal",
                                "clicks": 12,
                                "impressions": 200,
                                "position": 3.5,
                            },
                            {
                                "date": "2026-12-01",
                                "page_path": "/",
                                "query": "blog tecnico",
                                "clicks": 8,
                                "impressions": 150,
                                "position": 6.1,
                            },
                        ]
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_import.status_code, 200)
                self.assertEqual(res_import.json(), {"upserted": 2, "rejected": 0})

                # 6. Search console sync endpoint
                res_sync = await client.post(
                    "/api/v1/admin/metrics/search-console/sync",
                    json={"from_date": "2026-11-01", "to_date": "2026-12-01"},
                    headers=self.admin_headers,
                )
                self.assertEqual(res_sync.status_code, 200)
                self.assertEqual(
                    res_sync.json(),
                    {
                        "synced_rows": 18,
                        "from_date": "2026-11-01",
                        "to_date": "2026-12-01",
                        "source": "google_search_console",
                    },
                )
        finally:
            app.dependency_overrides.clear()
            await provider.close()

    async def test_http_error_mapping_and_metrics_disabled_flag(self):
        # 1. METRICS_ENABLED=false -> 503 without calling metrics-api
        called = False

        def fail_if_called(request: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(200, json={"data": {}})

        disabled_service, disabled_provider, _ = self._build_service(
            fail_if_called, metrics_enabled=False
        )
        app.dependency_overrides[get_metrics_service] = lambda: disabled_service
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get(
                    "/api/v1/admin/metrics/articles/top",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                    },
                    headers=self.admin_headers,
                )
            self.assertEqual(res.status_code, 503)
            self.assertEqual(res.json()["error"]["code"], "METRICS_UNAVAILABLE")
            self.assertFalse(called)
        finally:
            app.dependency_overrides.clear()
            await disabled_provider.close()

        # 2. HTTP translation for UNAUTHORIZED (502), INVALID_DATE_RANGE (400), GSC_NOT_CONFIGURED (409), GSC_SYNC_ERROR (502), timeout (503)
        error_cases = [
            (
                "401_to_502",
                lambda req: httpx.Response(
                    401,
                    json={"errors": [{"message": "bad key", "extensions": {"code": "UNAUTHORIZED"}}]},
                ),
                "POST",
                "/api/v1/admin/metrics/search-console/sync",
                {"from_date": "2026-11-01", "to_date": "2026-12-01"},
                502,
                "BAD_GATEWAY",
            ),
            (
                "invalid_range_to_400",
                lambda req: httpx.Response(
                    200,
                    json={
                        "errors": [
                            {
                                "message": "fromDate debe ser menor que toDate",
                                "extensions": {"code": "INVALID_DATE_RANGE"},
                            }
                        ]
                    },
                ),
                "GET",
                "/api/v1/admin/metrics/articles/top?from_date=2026-12-01T00:00:00Z&to_date=2026-11-01T00:00:00Z",
                None,
                400,
                "VALIDATION_ERROR",
            ),
            (
                "gsc_not_configured_to_409",
                lambda req: httpx.Response(
                    200,
                    json={
                        "errors": [
                            {
                                "message": "Falta GSC_CREDENTIALS_JSON",
                                "extensions": {"code": "GSC_NOT_CONFIGURED"},
                            }
                        ]
                    },
                ),
                "POST",
                "/api/v1/admin/metrics/search-console/sync",
                {"from_date": "2026-11-01", "to_date": "2026-12-01"},
                409,
                "GSC_NOT_CONFIGURED",
            ),
            (
                "gsc_sync_error_to_502",
                lambda req: httpx.Response(
                    200,
                    json={
                        "errors": [
                            {
                                "message": "Google API failure",
                                "extensions": {"code": "GSC_SYNC_ERROR"},
                            }
                        ]
                    },
                ),
                "POST",
                "/api/v1/admin/metrics/search-console/sync",
                {"from_date": "2026-11-01", "to_date": "2026-12-01"},
                502,
                "GSC_SYNC_ERROR",
            ),
            (
                "timeout_to_503",
                lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout")),
                "GET",
                "/api/v1/admin/metrics/search-console?from_date=2026-11-01&to_date=2026-12-01",
                None,
                503,
                "METRICS_UNAVAILABLE",
            ),
        ]

        for name, handler, method, path, body, expected_status, expected_code in error_cases:
            with self.subTest(case=name):
                svc, prov, _ = self._build_service(handler)

                def _override_service(target=svc):
                    return target

                app.dependency_overrides[get_metrics_service] = lambda: _override_service()
                try:
                    transport = httpx.ASGITransport(app=app)
                    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                        res = await client.request(method, path, json=body, headers=self.admin_headers)
                    self.assertEqual(res.status_code, expected_status)
                    self.assertEqual(res.json()["error"]["code"], expected_code)
                finally:
                    app.dependency_overrides.clear()
                    await prov.close()


class TestPgPublicationBatchSlugLookup(unittest.IsolatedAsyncioTestCase):
    async def test_get_metadata_by_slugs_executes_batch_any_query_and_skips_empty(self):
        class FakeConn:
            def __init__(self):
                self.calls = []

            async def fetch(self, query, *args):
                self.calls.append((query, args))
                return [
                    {
                        "publication_id": 1,
                        "slug": "post-a",
                        "title": "Post A",
                        "status": "PUBLISHED",
                        "published_at": datetime(2026, 11, 1, tzinfo=timezone.utc),
                        "category_id": 3,
                        "category_name": "Backend",
                        "category_slug": "backend",
                    }
                ]

        conn = FakeConn()
        repo = PgPublicationRepository(conn)  # type: ignore[arg-type]

        empty = await repo.get_metadata_by_slugs([])
        self.assertEqual(empty, [])
        self.assertEqual(conn.calls, [])

        rows = await repo.get_metadata_by_slugs(["post-a", "post-b"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Post A")
        self.assertEqual(len(conn.calls), 1)
        self.assertIn("WHERE p.slug = ANY($1::text[])", conn.calls[0][0])
        self.assertEqual(conn.calls[0][1], (["post-a", "post-b"],))


if __name__ == "__main__":
    unittest.main()
