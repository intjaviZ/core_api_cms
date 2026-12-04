import copy
from datetime import datetime, timezone
import os
import unittest
import urllib.request
import httpx

from app.core.config import DEFAULT_TEMPLATE_CONFIG, load_settings
from app.integrations.builder.http_site_builder import HttpSiteBuilder
from app.integrations.builder.snapshot import (
    build_preview_snapshot,
    build_publication_snapshot,
)
from app.services.ports.site_builder import BuilderRejectedError
from scripts.resync_builder import resync_publications
from tests.test_content_flows import (
    FakeCategoryRepo,
    FakePublicationRepo,
    FakeSiteBuilder,
    InMemoryStore,
)

try:
    import pytest  # type: ignore

    integration_mark = pytest.mark.integration
except ImportError:
    def integration_mark(cls):
        return cls


def _builder_is_reachable() -> tuple[bool, str]:
    try:
        settings = load_settings()
    except Exception:
        return False, "BUILDER_BASE_URL no configurada"
    try:
        with urllib.request.urlopen(f"{settings.builder_base_url}/health", timeout=2) as resp:
            return resp.status == 200, settings.builder_base_url
    except Exception as exc:
        return False, f"Builder no responde en {settings.builder_base_url}: {exc}"


class TestResyncScript(unittest.IsolatedAsyncioTestCase):
    def _make_store_with_pubs(self):
        store = InMemoryStore()
        now = datetime(2026, 10, 13, 10, 0, 0, tzinfo=timezone.utc)
        store.publications = [
            {
                "publication_id": 2,
                "title": "Archivada",
                "slug": "pub-archivada",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "paragraph", "text": "Bye"}],
                "status": "ARCHIVED",
                "public_url": "https://old.local/pub-archivada.html",
                "published_at": now,
                "archived_at": now,
                "frozen_template": copy.deepcopy(DEFAULT_TEMPLATE_CONFIG),
                "published_by_name": "Admin Demo",
            },
            {
                "publication_id": 1,
                "title": "Publicada",
                "slug": "pub-activa",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "paragraph", "text": "Hola"}],
                "status": "PUBLISHED",
                "public_url": "https://old.local/pub-activa.html",
                "published_at": now,
                "archived_at": None,
                "frozen_template": copy.deepcopy(DEFAULT_TEMPLATE_CONFIG),
                "published_by_name": "Admin Demo",
            },
        ]
        return store

    async def test_resync_dry_run_does_not_call_builder_or_modify_db(self):
        store = self._make_store_with_pubs()
        builder = FakeSiteBuilder()
        summary = await resync_publications(
            pub_repo=FakePublicationRepo(store),
            category_repo=FakeCategoryRepo(store),
            site_builder=builder,
            dry_run=True,
        )
        self.assertEqual(summary.ok, 2)
        self.assertEqual(summary.failed, [])
        self.assertEqual(builder.calls, [])
        pub1 = next(p for p in store.publications if p["publication_id"] == 1)
        self.assertEqual(pub1["public_url"], "https://old.local/pub-activa.html")

    async def test_resync_real_orders_by_id_updates_url_and_deletes_archived(self):
        store = self._make_store_with_pubs()
        builder = FakeSiteBuilder()
        summary = await resync_publications(
            pub_repo=FakePublicationRepo(store),
            category_repo=FakeCategoryRepo(store),
            site_builder=builder,
            dry_run=False,
        )
        self.assertEqual(summary.ok, 2)
        self.assertEqual(summary.failed, [])
        # Processed in publication_id ascending order: 1 (PUBLISHED) then 2 (ARCHIVED)
        self.assertEqual([c[0] for c in builder.calls], ["publish_page", "delete_page"])
        self.assertEqual(builder.calls[0][1]["slug"], "pub-activa")
        self.assertEqual(builder.calls[1][1], "pub-archivada")

        pub1 = next(p for p in store.publications if p["publication_id"] == 1)
        self.assertEqual(pub1["public_url"], "https://misitio.com/pub-activa/")

    async def test_resync_reports_failures_without_stopping(self):
        store = self._make_store_with_pubs()
        builder = FakeSiteBuilder()
        builder.publish_error = BuilderRejectedError(
            "Bloque inválido", [{"field": "blocks.0.type", "issue": "list no soportado"}]
        )
        summary = await resync_publications(
            pub_repo=FakePublicationRepo(store),
            category_repo=FakeCategoryRepo(store),
            site_builder=builder,
            dry_run=False,
        )
        self.assertEqual(summary.ok, 1)
        self.assertEqual(len(summary.failed), 1)
        self.assertEqual(summary.failed[0][0], 1)
        self.assertIn("Rechazado por Builder", summary.failed[0][2])


@integration_mark
class TestBuilderRealIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_real_builder_preview_publish_and_delete(self):
        reachable, info = _builder_is_reachable()
        if not reachable:
            self.skipTest(f"Prueba de integración omitida: {info}")

        settings = load_settings()
        builder = HttpSiteBuilder(
            base_url=settings.builder_base_url,
            timeout_seconds=settings.builder_timeout_seconds,
        )
        slug = "core-api-integration-check"
        category = {"name": "Pruebas", "slug": "pruebas"}
        now = datetime(2026, 10, 13, 10, 0, 0, tzinfo=timezone.utc)
        draft = {
            "slug": slug,
            "title": "Prueba de integración Core y Builder",
            "meta_description": "Verificación automática",
            "content_blocks": [
                {"type": "header", "level": 2, "text": "Encabezado"},
                {"type": "paragraph", "text": "Párrafo de prueba."},
                {"type": "quote", "text": "Cita de prueba."},
                {"type": "code", "language": "python", "code": "print('ok')"},
            ],
        }
        publication = {
            **draft,
            "published_at": now,
            "frozen_template": DEFAULT_TEMPLATE_CONFIG,
            "published_by_name": "Admin Integración",
        }

        try:
            # 1. Preview in memory
            preview_snap = build_preview_snapshot(
                draft, category, DEFAULT_TEMPLATE_CONFIG, "Admin Integración"
            )
            html = await builder.render_preview(preview_snap)
            self.assertIn("<!doctype html>", html.lower())
            self.assertIn("Prueba de integración Core y Builder", html)

            # 2. Publish (PUT) -> created / idempotent checksum
            pub_snap = build_publication_snapshot(publication, category)
            first = await builder.publish_page(pub_snap)
            self.assertEqual(first.slug, slug)
            self.assertTrue(first.public_url.endswith(f"/{slug}/"))
            self.assertEqual(len(first.checksum_sha256), 64)

            second = await builder.publish_page(pub_snap)
            self.assertEqual(second.checksum_sha256, first.checksum_sha256)
            self.assertFalse(second.created)

            # 3. Delete (idempotent)
            await builder.delete_page(slug)
            await builder.delete_page(slug)
        finally:
            try:
                await builder.delete_page(slug)
            except Exception:
                pass
            await builder.close()


if __name__ == "__main__":
    unittest.main()
