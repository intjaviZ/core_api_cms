import unittest
import httpx

from app.integrations.builder.http_site_builder import HttpSiteBuilder
from app.services.ports.site_builder import (
    BuilderRejectedError,
    BuilderUnavailableError,
    BuiltPage,
)


class TestHttpSiteBuilder(unittest.IsolatedAsyncioTestCase):
    def _sample_snapshot(self):
        return {
            "slug": "mi-entrada",
            "title": "Mi entrada",
            "meta_description": "Meta",
            "category": {"name": "Tech", "slug": "tech"},
            "published_at": "2026-10-13T10:00:00Z",
            "blocks": [{"type": "paragraph", "text": "Hola"}],
        }

    def _make_builder(self, handler):
        transport = httpx.MockTransport(handler)
        client = httpx.AsyncClient(base_url="http://builder.test", transport=transport)
        return HttpSiteBuilder(base_url="http://builder.test", client=client), client

    async def test_publish_page_201_and_200(self):
        for status_code, created in ((201, True), (200, False)):
            def handler(request: httpx.Request, sc=status_code, cr=created):
                self.assertEqual(request.method, "PUT")
                self.assertEqual(request.url.path, "/api/v1/pages/mi-entrada")
                return httpx.Response(
                    sc,
                    json={
                        "slug": "mi-entrada",
                        "public_url": "https://misitio.com/mi-entrada/",
                        "checksum_sha256": "abc123",
                        "created": cr,
                    },
                )

            builder, client = self._make_builder(handler)
            try:
                result = await builder.publish_page(self._sample_snapshot())
                self.assertEqual(
                    result,
                    BuiltPage(
                        slug="mi-entrada",
                        public_url="https://misitio.com/mi-entrada/",
                        checksum_sha256="abc123",
                        created=created,
                    ),
                )
            finally:
                await client.aclose()

    async def test_delete_page_accepts_204_and_404(self):
        for status_code in (204, 404):
            def handler(request: httpx.Request, sc=status_code):
                self.assertEqual(request.method, "DELETE")
                self.assertEqual(request.url.path, "/api/v1/pages/mi-entrada")
                return httpx.Response(sc)

            builder, client = self._make_builder(handler)
            try:
                await builder.delete_page("mi-entrada")
            finally:
                await client.aclose()

    async def test_render_preview_returns_html(self):
        def handler(request: httpx.Request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/api/v1/render")
            return httpx.Response(
                200,
                text="<!doctype html><html><body>OK</body></html>",
                headers={"content-type": "text/html; charset=utf-8"},
            )

        builder, client = self._make_builder(handler)
        try:
            html = await builder.render_preview(self._sample_snapshot())
            self.assertIn("<!doctype html>", html)
        finally:
            await client.aclose()

    async def test_13_timeout_connect_error_5xx_and_unexpected_4xx_raise_unavailable(self):
        cases = [
            ("timeout", lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout"))),
            ("connect", lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused"))),
            ("500", lambda req: httpx.Response(500, json={"error": {"code": "INTERNAL_ERROR", "message": "boom"}})),
            ("503", lambda req: httpx.Response(503, text="unavailable")),
            ("404_on_put", lambda req: httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "nope"}})),
            ("422", lambda req: httpx.Response(422, json={"detail": []})),
            ("bad_json_on_201", lambda req: httpx.Response(201, text="not-json")),
        ]
        for name, handler in cases:
            with self.subTest(case=name):
                builder, client = self._make_builder(handler)
                try:
                    with self.assertRaises(BuilderUnavailableError):
                        await builder.publish_page(self._sample_snapshot())
                finally:
                    await client.aclose()

    async def test_13_400_validation_error_raises_builder_rejected_with_details(self):
        expected_details = [{"field": "blocks.2.url", "issue": "debe empezar con https://"}]

        def handler(request: httpx.Request):
            return httpx.Response(
                400,
                json={
                    "error": {
                        "code": "VALIDATION_ERROR",
                        "message": "El cuerpo no es válido",
                        "details": expected_details,
                    }
                },
            )

        builder, client = self._make_builder(handler)
        try:
            with self.assertRaises(BuilderRejectedError) as ctx:
                await builder.render_preview(self._sample_snapshot())
            self.assertEqual(ctx.exception.message, "El cuerpo no es válido")
            self.assertEqual(ctx.exception.details, expected_details)
        finally:
            await client.aclose()


if __name__ == "__main__":
    unittest.main()
