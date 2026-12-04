from datetime import datetime, timezone
import json
import unittest
import httpx

from app.core.dependencies import get_landing_service, get_site_builder
from app.core.security import create_tokens
from app.integrations.builder.http_site_builder import HttpSiteBuilder
from app.integrations.builder.snapshot import build_landing_snapshot
from app.main import app
from app.services.landing_service import LandingService
from app.services.ports.site_builder import (
    BuilderNotFoundError,
    BuilderRejectedError,
    BuilderUnavailableError,
    BuiltLanding,
    UploadedLandingAsset,
)
from tests.test_landing_api import (
    FakeLandingRepository,
    FakeLandingSiteBuilder,
    InMemoryLandingStore,
    InMemoryLandingTxManager,
)


class TestLandingSnapshotAndHttpBuilder(unittest.IsolatedAsyncioTestCase):
    def test_build_landing_snapshot_strips_db_metadata_and_preserves_order(self):
        profile = {
            "id": 1,
            "hero_name": "Javier Zárate",
            "h1": "Javier Zúñiga",
            "avatar_image_url": "assets/yo-1234abcd.jpg",
            "meta_description": "Portafolio técnico",
            "hero_segments": [
                {"text": "Construyo ", "accent": False},
                {"text": "sistemas distribuidos", "accent": True},
            ],
            "hero_primary_cta": {
                "label": "Proyectos",
                "target_type": "section",
                "target": "#proyectos",
            },
            "hero_secondary_cta": {
                "label": "Github",
                "target_type": "external",
                "target": "https://github.com/intjaviZ",
            },
            "about_paragraphs": ["Párrafo 1", "Párrafo 2"],
            "public_url": "https://misitio.com/landing/",
            "checksum_sha256": "abc",
            "published_at": datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            "updated_at": datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc),
            "updated_by": 1,
        }
        tools = [
            {"tool_id": 2, "name": "Docker", "image_url": "assets/docker-1.webp", "sort_order": 1},
            {"tool_id": 1, "name": "Python", "image_url": "assets/py-1.png", "sort_order": 0},
        ]
        experiences = [
            {
                "experience_id": 5,
                "title": "Core API",
                "project_url": "https://github.com/intjaviZ/core-api",
                "year": "2026",
                "description": "API del CMS",
                "technologies": ["FastAPI", "PostgreSQL"],
                "sort_order": 0,
            }
        ]
        presentations = [
            {
                "presentation_id": 3,
                "name": "Charla FastAPI",
                "event_type": "Conferencia",
                "description": "Hexagonal",
                "image_url": "assets/talk-1.jpg",
                "sort_order": 0,
            }
        ]

        snap = build_landing_snapshot(profile, tools, experiences, presentations)
        self.assertEqual(
            set(snap.keys()),
            {
                "hero_name",
                "h1",
                "avatar_image_url",
                "meta_description",
                "hero_segments",
                "hero_primary_cta",
                "hero_secondary_cta",
                "about_paragraphs",
                "tools",
                "experiences",
                "presentations",
                "updated_at",
            },
        )
        self.assertEqual(snap["hero_name"], "Javier Zárate")
        self.assertEqual(snap["avatar_image_url"], "assets/yo-1234abcd.jpg")
        self.assertEqual(
            snap["hero_primary_cta"],
            {"label": "Proyectos", "target_type": "section", "target": "#proyectos"},
        )
        self.assertEqual(
            snap["hero_secondary_cta"],
            {"label": "Github", "target_type": "external", "target": "https://github.com/intjaviZ"},
        )
        self.assertEqual(snap["updated_at"], "2026-12-03T12:00:00Z")
        self.assertEqual([t["name"] for t in snap["tools"]], ["Python", "Docker"])
        self.assertEqual(set(snap["tools"][0].keys()), {"name", "image_url"})
        self.assertEqual(
            set(snap["experiences"][0].keys()),
            {"title", "project_url", "year", "description", "technologies"},
        )
        self.assertEqual(
            set(snap["presentations"][0].keys()),
            {"name", "event_type", "description", "image_url"},
        )

    async def test_http_site_builder_landing_endpoints(self):
        captured: list[tuple[str, str, str | None]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured.append((request.method, request.url.path, request.url.query.decode("utf-8") or None))
            if request.method == "PUT" and request.url.path == "/api/v1/landing":
                return httpx.Response(
                    201,
                    json={
                        "public_url": "https://misitio.com/landing/",
                        "checksum_sha256": "deadbeef" * 8,
                        "created": True,
                    },
                )
            if request.method == "POST" and request.url.path == "/api/v1/landing/render":
                self.assertEqual(
                    request.url.params.get("asset_base_url"),
                    "http://127.0.0.1:8000/api/v1/public/landing",
                )
                return httpx.Response(
                    200,
                    text="<!doctype html><html><body><h1>Preview</h1></body></html>",
                    headers={"content-type": "text/html; charset=utf-8"},
                )
            if request.method == "POST" and request.url.path == "/api/v1/landing/assets":
                return httpx.Response(
                    201,
                    json={
                        "filename": "logo-12345678.png",
                        "relative_url": "assets/logo-12345678.png",
                        "public_url": "https://misitio.com/landing/assets/logo-12345678.png",
                        "content_type": "image/png",
                        "size_bytes": 8,
                    },
                )
            if request.method == "GET" and request.url.path == "/api/v1/landing/assets/logo-12345678.png":
                return httpx.Response(200, content=b"\x89PNG\r\n\x1a\n", headers={"content-type": "image/png"})
            if request.method == "GET" and request.url.path == "/api/v1/landing/assets/missing.png":
                return httpx.Response(
                    404,
                    json={"error": {"code": "NOT_FOUND", "message": "No existe", "details": []}},
                )
            if request.method == "DELETE" and request.url.path == "/api/v1/landing/assets/logo-12345678.png":
                return httpx.Response(204)
            raise AssertionError(f"Unexpected request: {request.method} {request.url}")

        client = httpx.AsyncClient(base_url="http://builder.test", transport=httpx.MockTransport(handler))
        builder = HttpSiteBuilder(base_url="http://builder.test", client=client)
        try:
            built = await builder.publish_landing({"h1": "Hola"})
            self.assertEqual(
                built,
                BuiltLanding(
                    public_url="https://misitio.com/landing/",
                    checksum_sha256="deadbeef" * 8,
                    created=True,
                ),
            )

            html = await builder.render_landing_preview(
                {"h1": "Hola"},
                asset_base_url="http://127.0.0.1:8000/api/v1/public/landing",
            )
            self.assertIn("<h1>Preview</h1>", html)

            uploaded = await builder.upload_landing_asset("logo.png", b"\x89PNG\r\n\x1a\n", "image/png")
            self.assertEqual(
                uploaded,
                UploadedLandingAsset(
                    filename="logo-12345678.png",
                    relative_url="assets/logo-12345678.png",
                    public_url="https://misitio.com/landing/assets/logo-12345678.png",
                    content_type="image/png",
                    size_bytes=8,
                ),
            )

            raw_bytes, ct = await builder.get_landing_asset("logo-12345678.png")
            self.assertEqual(raw_bytes, b"\x89PNG\r\n\x1a\n")
            self.assertEqual(ct, "image/png")

            with self.assertRaises(BuilderNotFoundError):
                await builder.get_landing_asset("missing.png")

            await builder.delete_landing_asset("logo-12345678.png")
        finally:
            await client.aclose()


class TestLandingAssetsPreviewAndPublish(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = InMemoryLandingStore()
        self.repo = FakeLandingRepository(self.store)
        self.tx = InMemoryLandingTxManager(self.store)
        self.builder = FakeLandingSiteBuilder()
        self.service = LandingService(self.repo, self.builder, self.tx)

        app.dependency_overrides[get_landing_service] = lambda: self.service
        app.dependency_overrides[get_site_builder] = lambda: self.builder

        token = create_tokens(1, "admin@cms.com")["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()

    async def _seed_valid_profile(self):
        res = await self.client.put(
            "/api/v1/admin/landing/profile",
            json={
                "hero_name": "Javier Zárate",
                "h1": "Javier Zúñiga",
                "avatar_image_url": "assets/yo-1234abcd.jpg",
                "meta_description": "Portafolio",
                "hero_segments": [
                    {"text": "Hola, construyo ", "accent": False},
                    {"text": "APIs limpias", "accent": True},
                ],
                "hero_primary_cta": {
                    "label": "Proyectos",
                    "target_type": "section",
                    "target": "#proyectos",
                },
                "hero_secondary_cta": {
                    "label": "Github",
                    "target_type": "external",
                    "target": "https://github.com/intjaviZ",
                },
                "about_paragraphs": ["Ingeniero de software."],
            },
            headers=self.headers,
        )
        self.assertEqual(res.status_code, 200)

    async def test_asset_upload_public_proxy_and_delete(self):
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        res_upload = await self.client.post(
            "/api/v1/admin/landing/assets",
            files={"file": ("docker.png", png_bytes, "image/png")},
            headers=self.headers,
        )
        self.assertEqual(res_upload.status_code, 201)
        data = res_upload.json()
        self.assertEqual(data["filename"], "uploaded-a1b2c3d4.png")
        self.assertEqual(data["relative_url"], "assets/uploaded-a1b2c3d4.png")
        self.assertEqual(
            data["preview_url"],
            "http://testserver/api/v1/public/landing/assets/uploaded-a1b2c3d4.png",
        )
        self.assertEqual(data["content_type"], "image/png")
        self.assertEqual(data["size_bytes"], len(png_bytes))

        # Public proxy works WITHOUT Authorization header and sets Cache-Control
        res_public = await self.client.get(data["preview_url"])
        self.assertEqual(res_public.status_code, 200)
        self.assertEqual(res_public.content, png_bytes)
        self.assertEqual(res_public.headers["content-type"], "image/png")
        self.assertEqual(res_public.headers["cache-control"], "public, max-age=3600")

        # Missing public asset -> 404
        res_404 = await self.client.get("/api/v1/public/landing/assets/no-existe.png")
        self.assertEqual(res_404.status_code, 404)
        self.assertEqual(res_404.json()["error"]["code"], "NOT_FOUND")

        # Invalid filename -> 400
        res_bad_name = await self.client.get("/api/v1/public/landing/assets/bad..name.png")
        self.assertEqual(res_bad_name.status_code, 400)
        self.assertEqual(res_bad_name.json()["error"]["code"], "VALIDATION_ERROR")

        # Disallowed MIME type -> 400 without calling builder
        calls_before = len(self.builder.calls)
        res_bad_mime = await self.client.post(
            "/api/v1/admin/landing/assets",
            files={"file": ("doc.txt", b"hello", "text/plain")},
            headers=self.headers,
        )
        self.assertEqual(res_bad_mime.status_code, 400)
        self.assertEqual(len(self.builder.calls), calls_before)

        # Oversized file (> 5 MB) -> 400 without calling builder
        huge = b"x" * (5 * 1024 * 1024 + 1)
        res_huge = await self.client.post(
            "/api/v1/admin/landing/assets",
            files={"file": ("huge.png", huge, "image/png")},
            headers=self.headers,
        )
        self.assertEqual(res_huge.status_code, 400)
        self.assertEqual(len(self.builder.calls), calls_before)

        # Delete asset
        res_del = await self.client.delete(
            f"/api/v1/admin/landing/assets/{data['filename']}",
            headers=self.headers,
        )
        self.assertEqual(res_del.status_code, 204)

    async def test_preview_returns_html_without_modifying_published_state(self):
        # Incomplete profile -> 400 without calling builder
        res_incomplete = await self.client.get(
            "/api/v1/admin/landing/preview", headers=self.headers
        )
        self.assertEqual(res_incomplete.status_code, 400)
        self.assertEqual(res_incomplete.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self.builder.calls, [])

        await self._seed_valid_profile()

        # Empty hero_name in DB -> 400 VALIDATION_ERROR on preview without calling builder
        self.store.profile["hero_name"] = "   "
        res_empty_name = await self.client.get(
            "/api/v1/admin/landing/preview", headers=self.headers
        )
        self.assertEqual(res_empty_name.status_code, 400)
        self.assertEqual(res_empty_name.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertIn(
            {"field": "hero_name", "issue": "required"},
            res_empty_name.json()["error"]["details"],
        )
        self.assertEqual(self.builder.calls, [])
        self.store.profile["hero_name"] = "Javier Zárate"

        res_preview = await self.client.get(
            "/api/v1/admin/landing/preview", headers=self.headers
        )
        self.assertEqual(res_preview.status_code, 200)
        self.assertIn("text/html", res_preview.headers["content-type"])
        self.assertIn("Javier Zúñiga", res_preview.text)

        # Published state untouched
        self.assertIsNone(self.store.profile["published_at"])
        self.assertIsNone(self.store.profile["public_url"])

        # asset_base_url passed pointing to /api/v1/public/landing
        op, payload = self.builder.calls[-1]
        self.assertEqual(op, "render_landing_preview")
        self.assertEqual(payload["asset_base_url"], "http://testserver/api/v1/public/landing")

    async def test_publish_persists_state_and_builder_failure_preserves_previous_state(self):
        # Incomplete profile -> 400
        res_inc = await self.client.post("/api/v1/admin/landing/publish", headers=self.headers)
        self.assertEqual(res_inc.status_code, 400)
        self.assertEqual(self.builder.calls, [])

        await self._seed_valid_profile()

        # First publish succeeds
        res_pub = await self.client.post("/api/v1/admin/landing/publish", headers=self.headers)
        self.assertEqual(res_pub.status_code, 200)
        body = res_pub.json()
        self.assertEqual(body["public_url"], "https://misitio.com/landing/")
        self.assertEqual(body["checksum_sha256"], "a1b2c3d4" * 8)
        self.assertTrue(body["created"])
        self.assertIsNotNone(body["published_at"])

        first_published_at = self.store.profile["published_at"]
        first_public_url = self.store.profile["public_url"]
        first_checksum = self.store.profile["checksum_sha256"]

        # Subsequent builder failure -> 502 and previous published state stays intact
        self.builder.publish_error = BuilderUnavailableError("builder down")
        res_fail = await self.client.post("/api/v1/admin/landing/publish", headers=self.headers)
        self.assertEqual(res_fail.status_code, 502)
        self.assertEqual(res_fail.json()["error"]["code"], "BAD_GATEWAY")
        self.assertEqual(self.store.profile["published_at"], first_published_at)
        self.assertEqual(self.store.profile["public_url"], first_public_url)
        self.assertEqual(self.store.profile["checksum_sha256"], first_checksum)

        # Builder 400 rejection -> 400 with details
        self.builder.publish_error = BuilderRejectedError(
            "Snapshot inválido", [{"field": "h1", "issue": "invalid"}]
        )
        res_rej = await self.client.post("/api/v1/admin/landing/publish", headers=self.headers)
        self.assertEqual(res_rej.status_code, 400)
        self.assertEqual(res_rej.json()["error"]["details"], [{"field": "h1", "issue": "invalid"}])
        self.assertEqual(self.store.profile["published_at"], first_published_at)


if __name__ == "__main__":
    unittest.main()
