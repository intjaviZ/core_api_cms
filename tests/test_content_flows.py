from contextlib import asynccontextmanager
import copy
from datetime import datetime, timezone
import logging
import unittest
import httpx

from app.controllers.core_controllers import CoreController
from app.core.config import DEFAULT_TEMPLATE_CONFIG
from app.core.dependencies import get_controller
from app.core.security import create_tokens, hash_password
from app.main import app
from app.repositories.interfaces import (
    IAdminRepository,
    ICategoryRepository,
    IDraftRepository,
    IPublicationRepository,
    ITemplateRepository,
    ITransactionManager,
)
from app.services.core_services import (
    AuthService,
    CategoryService,
    ContentService,
    TemplateService,
)
from app.services.ports.site_builder import (
    BuilderRejectedError,
    BuilderUnavailableError,
    BuiltPage,
)


class InMemoryStore:
    def __init__(self):
        now = datetime(2026, 10, 13, 10, 0, 0, tzinfo=timezone.utc)
        self.admins = [
            {
                "admin_id": 1,
                "name": "Admin Demo",
                "email": "admin@cms.com",
                "password_hash": hash_password("secret"),
                "status": "ACTIVE",
                "created_at": now,
            }
        ]
        self.categories = [
            {
                "category_id": 1,
                "name": "Tecnología",
                "slug": "tecnologia",
                "description": "Tech",
            }
        ]
        self.templates = [
            {
                "template_id": 1,
                "name": "Default",
                "description": "Base",
                "html": "<html>{{content}}</html>",
                "css": "body{}",
                "config": copy.deepcopy(DEFAULT_TEMPLATE_CONFIG),
            }
        ]
        self.drafts = [
            {
                "draft_id": 1,
                "title": "Mi primera entrada",
                "slug": "mi-primera-entrada",
                "meta_description": "Primer post del blog",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [
                    {"type": "header", "level": 2, "text": "Bienvenidos al blog"},
                    {"type": "paragraph", "text": "Contenido válido."},
                    {"type": "code", "language": "python", "code": "print('hola')"},
                ],
                "created_at": now,
                "updated_at": now,
            }
        ]
        self.publications = []


class InMemoryTxManager(ITransactionManager):
    def __init__(self, store: InMemoryStore):
        self.store = store
        self.fail_on_commit = False

    @asynccontextmanager
    async def transaction(self):
        drafts_backup = copy.deepcopy(self.store.drafts)
        pubs_backup = copy.deepcopy(self.store.publications)
        try:
            yield
            if self.fail_on_commit:
                raise RuntimeError("Simulated COMMIT failure")
        except Exception:
            self.store.drafts = drafts_backup
            self.store.publications = pubs_backup
            raise


class FakeAdminRepo(IAdminRepository):
    def __init__(self, store: InMemoryStore):
        self.store = store

    async def get_by_email(self, email: str) -> dict | None:
        return next((a for a in self.store.admins if a["email"] == email), None)

    async def get_by_id(self, admin_id: int) -> dict | None:
        return next((a for a in self.store.admins if a["admin_id"] == admin_id), None)


class FakeCategoryRepo(ICategoryRepository):
    def __init__(self, store: InMemoryStore):
        self.store = store

    async def get_all(self) -> list[dict]:
        return list(self.store.categories)

    async def get_by_id(self, category_id: int) -> dict | None:
        return next((c for c in self.store.categories if c["category_id"] == category_id), None)

    async def get_by_slug(self, slug: str) -> dict | None:
        return next((c for c in self.store.categories if c["slug"] == slug), None)

    async def create(self, data: dict) -> dict:
        new_id = max((c["category_id"] for c in self.store.categories), default=0) + 1
        rec = {"category_id": new_id, **data}
        self.store.categories.append(rec)
        return rec

    async def delete(self, category_id: int) -> None:
        self.store.categories = [c for c in self.store.categories if c["category_id"] != category_id]


class FakeTemplateRepo(ITemplateRepository):
    def __init__(self, store: InMemoryStore):
        self.store = store

    async def get_all(self) -> list[dict]:
        return list(self.store.templates)

    async def get_by_id(self, template_id: int) -> dict | None:
        return next((t for t in self.store.templates if t["template_id"] == template_id), None)

    async def create(self, data: dict) -> dict:
        new_id = max((t["template_id"] for t in self.store.templates), default=0) + 1
        rec = {"template_id": new_id, **data, "config": copy.deepcopy(DEFAULT_TEMPLATE_CONFIG)}
        self.store.templates.append(rec)
        return rec

    async def delete(self, template_id: int) -> None:
        self.store.templates = [t for t in self.store.templates if t["template_id"] != template_id]


class FakeDraftRepo(IDraftRepository):
    def __init__(self, store: InMemoryStore):
        self.store = store

    async def get_all(self, category_id: int | None = None) -> list[dict]:
        items = self.store.drafts
        if category_id is not None:
            items = [d for d in items if d["category_id"] == category_id]
        return list(items)

    async def get_by_id(self, draft_id: int) -> dict | None:
        return next((d for d in self.store.drafts if d["draft_id"] == draft_id), None)

    async def get_by_id_for_update(self, draft_id: int) -> dict | None:
        return await self.get_by_id(draft_id)

    async def get_by_slug(self, slug: str) -> dict | None:
        return next((d for d in self.store.drafts if d["slug"] == slug), None)

    async def create(self, data: dict) -> dict:
        new_id = max((d["draft_id"] for d in self.store.drafts), default=0) + 1
        now = datetime.now(timezone.utc)
        rec = {"draft_id": new_id, **data, "created_at": now, "updated_at": now}
        self.store.drafts.append(rec)
        return rec

    async def update(self, draft_id: int, data: dict) -> dict:
        draft = await self.get_by_id(draft_id)
        draft.update({**data, "updated_at": datetime.now(timezone.utc)})
        return draft

    async def delete(self, draft_id: int) -> None:
        self.store.drafts = [d for d in self.store.drafts if d["draft_id"] != draft_id]


class FakePublicationRepo(IPublicationRepository):
    def __init__(self, store: InMemoryStore):
        self.store = store

    async def get_all(self, status: str | None = None, category_id: int | None = None) -> list[dict]:
        items = self.store.publications
        if status is not None:
            items = [p for p in items if p["status"] == status]
        if category_id is not None:
            items = [p for p in items if p["category_id"] == category_id]
        return list(items)

    async def get_all_ordered_by_id(self) -> list[dict]:
        return sorted(self.store.publications, key=lambda p: p["publication_id"])

    async def get_by_id(self, publication_id: int) -> dict | None:
        return next((p for p in self.store.publications if p["publication_id"] == publication_id), None)

    async def get_by_id_for_update(self, publication_id: int) -> dict | None:
        return await self.get_by_id(publication_id)

    async def get_by_slug(self, slug: str) -> dict | None:
        return next((p for p in self.store.publications if p["slug"] == slug), None)

    async def create(self, data: dict) -> dict:
        new_id = max((p["publication_id"] for p in self.store.publications), default=0) + 1
        rec = {"publication_id": new_id, **copy.deepcopy(data)}
        self.store.publications.append(rec)
        return rec

    async def update_status(self, publication_id: int, status: str, archived_at=None) -> dict:
        pub = await self.get_by_id(publication_id)
        pub["status"] = status
        pub["archived_at"] = archived_at
        return pub

    async def update_public_url(self, publication_id: int, public_url: str) -> dict:
        pub = await self.get_by_id(publication_id)
        pub["public_url"] = public_url
        return pub


class FakeSiteBuilder:
    def __init__(self):
        self.calls: list[tuple[str, object]] = []
        self.publish_error: Exception | None = None
        self.delete_error: Exception | None = None
        self.preview_error: Exception | None = None

    async def publish_page(self, snapshot: dict) -> BuiltPage:
        self.calls.append(("publish_page", copy.deepcopy(snapshot)))
        if self.publish_error:
            raise self.publish_error
        slug = snapshot["slug"]
        return BuiltPage(
            slug=slug,
            public_url=f"https://misitio.com/{slug}/",
            checksum_sha256="deadbeef" * 8,
            created=True,
        )

    async def delete_page(self, slug: str) -> None:
        self.calls.append(("delete_page", slug))
        if self.delete_error:
            raise self.delete_error

    async def render_preview(self, snapshot: dict) -> str:
        self.calls.append(("render_preview", copy.deepcopy(snapshot)))
        if self.preview_error:
            raise self.preview_error
        return f"<!doctype html><html><body><h1>{snapshot['title']}</h1></body></html>"


class TestContentFlows(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = InMemoryStore()
        self.tx_manager = InMemoryTxManager(self.store)
        self.builder = FakeSiteBuilder()

        def override_get_controller() -> CoreController:
            admin_repo = FakeAdminRepo(self.store)
            cat_repo = FakeCategoryRepo(self.store)
            tpl_repo = FakeTemplateRepo(self.store)
            draft_repo = FakeDraftRepo(self.store)
            pub_repo = FakePublicationRepo(self.store)
            return CoreController(
                auth_service=AuthService(admin_repo),
                category_service=CategoryService(cat_repo, draft_repo, pub_repo),
                template_service=TemplateService(tpl_repo, draft_repo, pub_repo),
                content_service=ContentService(
                    draft_repo=draft_repo,
                    pub_repo=pub_repo,
                    category_repo=cat_repo,
                    template_repo=tpl_repo,
                    admin_repo=admin_repo,
                    site_builder=self.builder,
                    tx_manager=self.tx_manager,
                ),
            )

        app.dependency_overrides[get_controller] = override_get_controller
        token = create_tokens(1, "admin@cms.com")["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()

    # --- Test 4 & Test 7 ---
    async def test_4_and_7_publish_success_and_retry_returns_404(self):
        res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertEqual(body["status"], "PUBLISHED")
        self.assertEqual(body["public_url"], "https://misitio.com/mi-primera-entrada/")
        self.assertNotIn("frozen_template", body)
        self.assertNotIn("published_by_name", body)

        # Draft deleted, publication stored with frozen_template & published_by_name
        self.assertEqual(len(self.store.drafts), 0)
        self.assertEqual(len(self.store.publications), 1)
        stored_pub = self.store.publications[0]
        self.assertEqual(stored_pub["frozen_template"], DEFAULT_TEMPLATE_CONFIG)
        self.assertEqual(stored_pub["published_by_name"], "Admin Demo")

        # Builder called once with PUT snapshot
        self.assertEqual(len(self.builder.calls), 1)
        op, snap = self.builder.calls[0]
        self.assertEqual(op, "publish_page")
        self.assertEqual(snap["slug"], "mi-primera-entrada")
        self.assertEqual(snap["author"], "Admin Demo")
        self.assertEqual(snap["template"], DEFAULT_TEMPLATE_CONFIG)

        # Test 7: Retry after success -> 404
        retry = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)
        self.assertEqual(retry.status_code, 404)

    # --- Test 5 ---
    async def test_5_publish_builder_failure_rolls_back_and_compensates_delete(self):
        self.builder.publish_error = BuilderUnavailableError("timeout")
        res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)

        self.assertEqual(res.status_code, 502)
        self.assertEqual(res.json()["error"]["code"], "BAD_GATEWAY")
        self.assertIn("No se aplicó ningún cambio", res.json()["error"]["message"])
        self.assertEqual(len(self.store.drafts), 1)
        self.assertEqual(len(self.store.publications), 0)
        self.assertEqual([c[0] for c in self.builder.calls], ["publish_page", "delete_page"])
        self.assertEqual(self.builder.calls[1][1], "mi-primera-entrada")

    async def test_5b_publish_commit_failure_rolls_back_and_compensates_delete(self):
        self.tx_manager.fail_on_commit = True
        res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)

        self.assertEqual(res.status_code, 500)
        self.assertEqual(len(self.store.drafts), 1)
        self.assertEqual(len(self.store.publications), 0)
        self.assertEqual([c[0] for c in self.builder.calls], ["publish_page", "delete_page"])

    async def test_5c_compensation_failure_logs_and_does_not_hide_original_error(self):
        self.builder.publish_error = BuilderUnavailableError("down")
        self.builder.delete_error = BuilderUnavailableError("still down")

        with self.assertLogs("app.services.core_services", level=logging.ERROR) as cm:
            res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)

        self.assertEqual(res.status_code, 502)
        self.assertTrue(
            any("estado inconsistente: ejecutar resincronización" in line for line in cm.output)
        )

    # --- Test 6 ---
    async def test_6_publish_duplicate_slug_returns_409_without_calling_builder(self):
        self.store.publications.append(
            {
                "publication_id": 99,
                "title": "Ya existe",
                "slug": "mi-primera-entrada",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "paragraph", "text": "Hola"}],
                "status": "ARCHIVED",
                "public_url": "https://misitio.com/mi-primera-entrada/",
                "published_at": datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc),
                "archived_at": datetime(2026, 10, 2, 10, 0, 0, tzinfo=timezone.utc),
                "frozen_template": copy.deepcopy(DEFAULT_TEMPLATE_CONFIG),
                "published_by_name": "Admin Demo",
            }
        )
        res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.builder.calls, [])

    async def test_6b_publish_invalid_draft_returns_400_without_calling_builder(self):
        self.store.drafts[0]["title"] = "x" * 71
        self.store.drafts[0]["content_blocks"] = [{"type": "paragraph", "text": ""}]
        res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self.builder.calls, [])

    # --- Test 8, 9, 10 ---
    async def test_8_9_10_archive_restore_with_frozen_template_and_conflict(self):
        # Publish first
        pub_res = await self.client.post("/api/v1/drafts/1/publish", headers=self.headers)
        self.assertEqual(pub_res.status_code, 201)
        pub_id = pub_res.json()["publication_id"]
        original_published_at = self.store.publications[0]["published_at"]
        self.builder.calls.clear()

        # Test 10: Repeating PUBLISHED returns 409 without calling Builder
        same_pub = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "PUBLISHED"},
            headers=self.headers,
        )
        self.assertEqual(same_pub.status_code, 409)
        self.assertEqual(self.builder.calls, [])

        # Test 8 (failure): Archive fails when Builder fails -> 502, stays PUBLISHED, compensates publish
        self.builder.delete_error = BuilderUnavailableError("down")
        fail_arch = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "ARCHIVED"},
            headers=self.headers,
        )
        self.assertEqual(fail_arch.status_code, 502)
        self.assertEqual(self.store.publications[0]["status"], "PUBLISHED")
        self.assertIsNone(self.store.publications[0]["archived_at"])
        self.assertEqual([c[0] for c in self.builder.calls], ["delete_page", "publish_page"])
        self.builder.delete_error = None
        self.builder.calls.clear()

        # Test 8 (success): Archive succeeds
        arch_res = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "ARCHIVED"},
            headers=self.headers,
        )
        self.assertEqual(arch_res.status_code, 200)
        self.assertEqual(arch_res.json()["status"], "ARCHIVED")
        self.assertIsNotNone(arch_res.json()["archived_at"])
        self.assertEqual(self.builder.calls, [("delete_page", "mi-primera-entrada")])
        self.builder.calls.clear()

        # Test 10: Repeating ARCHIVED returns 409 without calling Builder
        same_arch = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "ARCHIVED"},
            headers=self.headers,
        )
        self.assertEqual(same_arch.status_code, 409)
        self.assertEqual(self.builder.calls, [])

        # Modify templates.config AFTER publication to verify restore uses frozen_template!
        self.store.templates[0]["config"] = {
            "regions": ["content"],
            "theme": {"font": "mono", "accent": "#000000", "max_width": "wide"},
        }

        # Test 9 (failure): Restore fails -> 502, stays ARCHIVED, compensates delete
        self.builder.publish_error = BuilderUnavailableError("down")
        fail_rest = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "PUBLISHED"},
            headers=self.headers,
        )
        self.assertEqual(fail_rest.status_code, 502)
        self.assertEqual(self.store.publications[0]["status"], "ARCHIVED")
        self.assertEqual([c[0] for c in self.builder.calls], ["publish_page", "delete_page"])
        self.builder.publish_error = None
        self.builder.calls.clear()

        # Test 9 (success): Restore uses frozen_template and original published_at
        rest_res = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "PUBLISHED"},
            headers=self.headers,
        )
        self.assertEqual(rest_res.status_code, 200)
        self.assertEqual(rest_res.json()["status"], "PUBLISHED")
        self.assertIsNone(rest_res.json()["archived_at"])
        self.assertEqual(len(self.builder.calls), 1)
        op, restored_snap = self.builder.calls[0]
        self.assertEqual(op, "publish_page")
        self.assertEqual(restored_snap["template"], DEFAULT_TEMPLATE_CONFIG)
        expected_iso = original_published_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        self.assertEqual(restored_snap["published_at"], expected_iso)

    # --- Test 11 ---
    async def test_11_preview_success_builder_down_and_builder_400(self):
        before_drafts = copy.deepcopy(self.store.drafts)
        before_pubs = copy.deepcopy(self.store.publications)

        res = await self.client.get("/api/v1/drafts/1/preview", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers["content-type"])
        self.assertIn("Mi primera entrada", res.text)
        self.assertEqual(self.store.drafts, before_drafts)
        self.assertEqual(self.store.publications, before_pubs)
        self.assertNotIn("published_at", self.builder.calls[0][1])

        # Builder down -> 502
        self.builder.preview_error = BuilderUnavailableError("down")
        res_502 = await self.client.get("/api/v1/drafts/1/preview", headers=self.headers)
        self.assertEqual(res_502.status_code, 502)
        self.assertEqual(res_502.json()["error"]["code"], "BAD_GATEWAY")

        # Builder 400 -> 400 with Builder details
        details = [{"field": "blocks.0.text", "issue": "String should have at least 1 character"}]
        self.builder.preview_error = BuilderRejectedError("El cuerpo no es válido", details)
        res_400 = await self.client.get("/api/v1/drafts/1/preview", headers=self.headers)
        self.assertEqual(res_400.status_code, 400)
        self.assertEqual(res_400.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(res_400.json()["error"]["details"], details)

    # --- Test 12 (HTTP endpoints) ---
    async def test_12_http_draft_validation_blocks_and_reserved_slugs(self):
        # Reserved slug on POST
        res_resv = await self.client.post(
            "/api/v1/drafts",
            json={
                "title": "Reservado",
                "slug": "categoria",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "paragraph", "text": "Hola"}],
            },
            headers=self.headers,
        )
        self.assertEqual(res_resv.status_code, 400)
        self.assertEqual(res_resv.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(
            res_resv.json()["error"]["details"],
            [{"field": "slug", "issue": "reserved"}],
        )

        # Reserved slug on PUT
        res_resv_put = await self.client.put(
            "/api/v1/drafts/1",
            json={
                "title": "Reservado",
                "slug": "sitemap",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "paragraph", "text": "Hola"}],
            },
            headers=self.headers,
        )
        self.assertEqual(res_resv_put.status_code, 400)
        self.assertEqual(
            res_resv_put.json()["error"]["details"],
            [{"field": "slug", "issue": "reserved"}],
        )

        # type: "list" rejected with 400 pointing to block
        res_list = await self.client.post(
            "/api/v1/drafts",
            json={
                "title": "Con lista",
                "slug": "con-lista",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "list", "items": ["a"], "ordered": False}],
            },
            headers=self.headers,
        )
        self.assertEqual(res_list.status_code, 400)
        self.assertEqual(res_list.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertTrue(
            any(d["field"].startswith("content_blocks.0") for d in res_list.json()["error"]["details"])
        )

        # code & header with level accepted
        res_ok = await self.client.post(
            "/api/v1/drafts",
            json={
                "title": "Con código",
                "slug": "con-codigo",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [
                    {"type": "header", "level": 3, "text": "Sección"},
                    {"type": "code", "language": "python", "code": "print(1)"},
                ],
            },
            headers=self.headers,
        )
        self.assertEqual(res_ok.status_code, 201)
        self.assertEqual(res_ok.json()["content_blocks"][0]["level"], 3)
        self.assertEqual(res_ok.json()["content_blocks"][1]["type"], "code")

        # Templates list does NOT expose config
        tpl_res = await self.client.get("/api/v1/templates", headers=self.headers)
        self.assertEqual(tpl_res.status_code, 200)
        self.assertNotIn("config", tpl_res.json()["data"][0])


if __name__ == "__main__":
    unittest.main()
