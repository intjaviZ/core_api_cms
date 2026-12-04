from datetime import datetime, timedelta, timezone
import json
import unittest
import httpx
import jwt

from app.core.dependencies import get_metrics_service
from app.core.security import ALGORITHM, SECRET_KEY, create_tokens
from app.integrations.metrics.graphql_client import HttpxMetricsProvider
from app.main import app
from app.services.metrics_service import MetricsService
from tests.test_metrics_integration import (
    FakeEditorialMetadataRepo,
    _sample_blog_overview_gql,
    _sample_organic_search_gql,
    _sample_top_articles_gql,
)


def _sample_landing_overview_gql() -> dict:
    data = _sample_blog_overview_gql()
    data["audience"]["pageviews"] = 430
    data["audience"]["sessions"] = 310
    data["audience"]["uniqueVisitors"] = 275
    return data


def _sample_landing_organic_gql() -> dict:
    return {
        "fromDate": "2026-11-01",
        "toDate": "2026-12-01",
        "totalClicks": 95,
        "totalImpressions": 1400,
        "ctr": 6.79,
        "avgPosition": 3.8,
        "topQueries": [
            {
                "query": "javier zuniga portafolio",
                "clicks": 60,
                "impressions": 800,
                "ctr": 7.5,
                "avgPosition": 2.4,
            }
        ],
        "topPages": [
            {
                "slug": None,
                "pagePath": "/landing/",
                "clicks": 95,
                "impressions": 1400,
                "ctr": 6.79,
                "avgPosition": 3.8,
            }
        ],
        "lastSyncedAt": "2026-12-01T06:00:00Z",
    }


class TestLandingMetricsIsolation(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tokens = create_tokens(1, "admin@cms.com")
        self.admin_headers = {"Authorization": f"Bearer {tokens['access_token']}"}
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
        self.editorial_rows = [
            {
                "publication_id": 7,
                "slug": "arquitectura-hexagonal",
                "title": "Arquitectura Hexagonal en FastAPI",
                "status": "PUBLISHED",
                "published_at": datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
                "category_id": 2,
                "category_name": "Ingeniería",
                "category_slug": "ingenieria",
            }
        ]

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

    async def test_landing_metrics_endpoints_require_admin_jwt(self):
        service, provider, _ = self._build_service(
            lambda req: httpx.Response(200, json={"data": {}})
        )
        app.dependency_overrides[get_metrics_service] = lambda: service
        endpoints = [
            (
                "GET",
                "/api/v1/admin/landing/metrics/overview?from_date=2026-11-01T00:00:00Z&to_date=2026-12-01T00:00:00Z",
                None,
            ),
            (
                "GET",
                "/api/v1/admin/landing/metrics/search-console?from_date=2026-11-01&to_date=2026-12-01",
                None,
            ),
            (
                "POST",
                "/api/v1/admin/landing/metrics/search-console/import",
                {
                    "rows": [
                        {
                            "date": "2026-12-01",
                            "page_path": "/landing/",
                            "query": "javier",
                            "clicks": 3,
                            "impressions": 50,
                            "position": 2.0,
                        }
                    ]
                },
            ),
            (
                "POST",
                "/api/v1/admin/landing/metrics/search-console/sync",
                {"from_date": "2026-11-01", "to_date": "2026-12-01"},
            ),
        ]
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                for method, path, body in endpoints:
                    with self.subTest(endpoint=f"{method} {path}"):
                        r_unauth = await client.request(method, path, json=body)
                        self.assertEqual(r_unauth.status_code, 401)
                        r_forb = await client.request(
                            method, path, json=body, headers=self.non_admin_headers
                        )
                        self.assertEqual(r_forb.status_code, 403)
        finally:
            app.dependency_overrides.clear()
            await provider.close()

    async def test_landing_overview_uses_site_landing_and_blog_overview_uses_site_blog(self):
        captured: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured.append(body)
            query = body["query"]
            site = body["variables"].get("site")
            if "BlogOverview" in query:
                self.assertEqual(site, "LANDING")
                return httpx.Response(
                    200,
                    json={"data": {"blogOverview": _sample_landing_overview_gql()}},
                )
            if "DashboardResumen" in query:
                self.assertEqual(site, "BLOG")
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "blogOverview": _sample_blog_overview_gql(),
                            "topArticles": _sample_top_articles_gql(),
                        }
                    },
                )
            raise AssertionError(f"Unexpected query: {query}")

        service, provider, editorial_repo = self._build_service(handler)
        app.dependency_overrides[get_metrics_service] = lambda: service
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                # 1. Landing overview -> site="LANDING", no top_articles, no editorial lookup
                res_landing = await client.get(
                    "/api/v1/admin/landing/metrics/overview",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                        "granularity": "DAY",
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_landing.status_code, 200)
                landing_data = res_landing.json()
                self.assertEqual(landing_data["audience"]["pageviews"], 430)
                self.assertNotIn("top_articles", landing_data)
                self.assertNotIn("overview", landing_data)
                self.assertEqual(editorial_repo.calls, [])
                self.assertEqual(captured[-1]["variables"]["site"], "LANDING")
                self.assertIn("$site: SiteScope = BLOG", captured[-1]["query"])

                # 2. Blog overview -> still invokes site="BLOG" and returns top_articles
                res_blog = await client.get(
                    "/api/v1/admin/metrics/overview",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                        "granularity": "DAY",
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_blog.status_code, 200)
                blog_data = res_blog.json()
                self.assertEqual(blog_data["overview"]["audience"]["pageviews"], 1250)
                self.assertEqual(len(blog_data["top_articles"]), 2)
                self.assertEqual(captured[-1]["variables"]["site"], "BLOG")
        finally:
            app.dependency_overrides.clear()
            await provider.close()

    async def test_landing_search_console_queries_and_mutations_use_site_landing(self):
        captured: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured.append(body)
            query = body["query"]
            site = body["variables"].get("site")
            if "OrganicSearch" in query:
                if site == "LANDING":
                    return httpx.Response(
                        200,
                        json={"data": {"organicSearchOverview": _sample_landing_organic_gql()}},
                    )
                return httpx.Response(
                    200,
                    json={"data": {"organicSearchOverview": _sample_organic_search_gql()}},
                )
            if "IngestGSC" in query:
                return httpx.Response(
                    200,
                    json={"data": {"ingestSearchConsoleMetrics": {"upserted": 1, "rejected": 0}}},
                )
            if "SyncGSC" in query:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "syncSearchConsole": {
                                "syncedRows": 5,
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
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                # GET landing search-console
                res_gsc = await client.get(
                    "/api/v1/admin/landing/metrics/search-console",
                    params={"from_date": "2026-11-01", "to_date": "2026-12-01", "limit": 10},
                    headers=self.admin_headers,
                )
                self.assertEqual(res_gsc.status_code, 200)
                gsc_data = res_gsc.json()
                self.assertEqual(gsc_data["total_clicks"], 95)
                self.assertEqual(gsc_data["top_pages"][0]["page_path"], "/landing/")
                self.assertNotIn("post_id", gsc_data["top_pages"][0])
                self.assertEqual(editorial_repo.calls, [])
                self.assertEqual(captured[-1]["variables"]["site"], "LANDING")

                # POST landing search-console/import
                res_imp = await client.post(
                    "/api/v1/admin/landing/metrics/search-console/import",
                    json={
                        "rows": [
                            {
                                "date": "2026-12-01",
                                "page_path": "/landing/",
                                "query": "javier zuniga",
                                "clicks": 10,
                                "impressions": 100,
                                "position": 2.5,
                            }
                        ]
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res_imp.status_code, 200)
                self.assertEqual(res_imp.json(), {"upserted": 1, "rejected": 0})
                self.assertEqual(captured[-1]["variables"]["site"], "LANDING")

                # POST landing search-console/sync
                res_sync = await client.post(
                    "/api/v1/admin/landing/metrics/search-console/sync",
                    json={"from_date": "2026-11-01", "to_date": "2026-12-01"},
                    headers=self.admin_headers,
                )
                self.assertEqual(res_sync.status_code, 200)
                self.assertEqual(res_sync.json()["synced_rows"], 5)
                self.assertEqual(captured[-1]["variables"]["site"], "LANDING")

                # Blog search-console still uses site="BLOG"
                res_blog_gsc = await client.get(
                    "/api/v1/admin/metrics/search-console",
                    params={"from_date": "2026-11-01", "to_date": "2026-12-01"},
                    headers=self.admin_headers,
                )
                self.assertEqual(res_blog_gsc.status_code, 200)
                self.assertEqual(captured[-1]["variables"]["site"], "BLOG")
        finally:
            app.dependency_overrides.clear()
            await provider.close()

    async def test_metrics_disabled_returns_503_on_landing_metrics(self):
        service, provider, _ = self._build_service(
            lambda req: httpx.Response(200, json={"data": {}}),
            metrics_enabled=False,
        )
        app.dependency_overrides[get_metrics_service] = lambda: service
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                res = await client.get(
                    "/api/v1/admin/landing/metrics/overview",
                    params={
                        "from_date": "2026-11-01T00:00:00Z",
                        "to_date": "2026-12-01T00:00:00Z",
                    },
                    headers=self.admin_headers,
                )
                self.assertEqual(res.status_code, 503)
                self.assertEqual(res.json()["error"]["code"], "METRICS_UNAVAILABLE")
        finally:
            app.dependency_overrides.clear()
            await provider.close()


if __name__ == "__main__":
    unittest.main()
