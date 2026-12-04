from contextlib import asynccontextmanager
import copy
from datetime import datetime, timedelta, timezone
import unittest
import httpx
import jwt

from app.controllers.core_controllers import CoreController
from app.core.dependencies import get_controller, get_landing_service
from app.core.security import ALGORITHM, SECRET_KEY, create_tokens
from app.main import app
from app.repositories.interfaces import ILandingRepository, ITransactionManager
from app.repositories.mock_repositories import MockLandingRepository
from app.schemas.landing import (
    DEFAULT_HERO_NAME,
    DEFAULT_PRIMARY_CTA,
    DEFAULT_SECONDARY_CTA,
)
from app.services.core_services import AuthService, CategoryService, ContentService, TemplateService
from app.services.landing_service import LandingService
from app.services.ports.site_builder import BuiltLanding, BuiltPage, UploadedLandingAsset
from tests.test_content_flows import (
    FakeAdminRepo,
    FakeCategoryRepo,
    FakeDraftRepo,
    FakePublicationRepo,
    FakeSiteBuilder,
    FakeTemplateRepo,
    InMemoryStore,
    InMemoryTxManager,
)


class InMemoryLandingStore:
    def __init__(self):
        now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.profile = {
            "id": 1,
            "hero_name": DEFAULT_HERO_NAME,
            "h1": "",
            "avatar_image_url": None,
            "meta_description": "",
            "hero_segments": [],
            "hero_primary_cta": copy.deepcopy(DEFAULT_PRIMARY_CTA),
            "hero_secondary_cta": copy.deepcopy(DEFAULT_SECONDARY_CTA),
            "about_paragraphs": [],
            "public_url": None,
            "checksum_sha256": None,
            "published_at": None,
            "updated_at": now,
            "updated_by": None,
        }
        self.tools: list[dict] = []
        self.experiences: list[dict] = []
        self.presentations: list[dict] = []
        self._tool_seq = 0
        self._exp_seq = 0
        self._pres_seq = 0


class InMemoryLandingTxManager(ITransactionManager):
    def __init__(self, store: InMemoryLandingStore):
        self.store = store

    @asynccontextmanager
    async def transaction(self):
        snapshot = (
            copy.deepcopy(self.store.profile),
            copy.deepcopy(self.store.tools),
            copy.deepcopy(self.store.experiences),
            copy.deepcopy(self.store.presentations),
        )
        try:
            yield
        except Exception:
            (
                self.store.profile,
                self.store.tools,
                self.store.experiences,
                self.store.presentations,
            ) = snapshot
            raise


class FakeLandingRepository(ILandingRepository):
    def __init__(self, store: InMemoryLandingStore):
        self.store = store

    async def get_profile(self) -> dict:
        return copy.deepcopy(self.store.profile)

    async def update_profile(self, data: dict, admin_id: int | None = None) -> dict:
        self.store.profile.update(
            {
                "hero_name": data["hero_name"],
                "h1": data["h1"],
                "avatar_image_url": data.get("avatar_image_url"),
                "meta_description": data.get("meta_description", ""),
                "hero_segments": copy.deepcopy(data["hero_segments"]),
                "hero_primary_cta": copy.deepcopy(data["hero_primary_cta"]),
                "hero_secondary_cta": copy.deepcopy(data["hero_secondary_cta"]),
                "about_paragraphs": list(data["about_paragraphs"]),
                "updated_at": datetime.now(timezone.utc),
                "updated_by": admin_id,
            }
        )
        return copy.deepcopy(self.store.profile)

    async def save_publish_metadata(
        self,
        public_url: str,
        checksum_sha256: str,
        published_at: datetime,
        admin_id: int | None = None,
    ) -> dict:
        self.store.profile.update(
            {
                "public_url": public_url,
                "checksum_sha256": checksum_sha256,
                "published_at": published_at,
                "updated_by": admin_id,
            }
        )
        return copy.deepcopy(self.store.profile)

    # --- Tools ---
    async def list_tools(self) -> list[dict]:
        return [
            copy.deepcopy(t)
            for t in sorted(self.store.tools, key=lambda item: (item["sort_order"], item["tool_id"]))
        ]

    async def get_tool(self, tool_id: int) -> dict | None:
        item = next((t for t in self.store.tools if t["tool_id"] == tool_id), None)
        return copy.deepcopy(item) if item else None

    async def create_tool(self, data: dict) -> dict:
        self.store._tool_seq += 1
        now = datetime.now(timezone.utc)
        rec = {
            "tool_id": self.store._tool_seq,
            "name": data["name"],
            "image_url": data["image_url"],
            "sort_order": data.get("sort_order", 0),
            "created_at": now,
            "updated_at": now,
        }
        self.store.tools.append(rec)
        return copy.deepcopy(rec)

    async def update_tool(self, tool_id: int, data: dict) -> dict | None:
        item = next((t for t in self.store.tools if t["tool_id"] == tool_id), None)
        if not item:
            return None
        item.update(
            {
                "name": data["name"],
                "image_url": data["image_url"],
                "sort_order": data.get("sort_order", 0),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return copy.deepcopy(item)

    async def delete_tool(self, tool_id: int) -> bool:
        before = len(self.store.tools)
        self.store.tools = [t for t in self.store.tools if t["tool_id"] != tool_id]
        return len(self.store.tools) < before

    async def reorder_tools(self, ids: list[int]) -> list[dict]:
        for sort_order, tool_id in enumerate(ids):
            for item in self.store.tools:
                if item["tool_id"] == tool_id:
                    item["sort_order"] = sort_order
                    item["updated_at"] = datetime.now(timezone.utc)
        return await self.list_tools()

    # --- Experiences ---
    async def list_experiences(self) -> list[dict]:
        return [
            copy.deepcopy(e)
            for e in sorted(
                self.store.experiences, key=lambda item: (item["sort_order"], item["experience_id"])
            )
        ]

    async def get_experience(self, experience_id: int) -> dict | None:
        item = next((e for e in self.store.experiences if e["experience_id"] == experience_id), None)
        return copy.deepcopy(item) if item else None

    async def create_experience(self, data: dict) -> dict:
        self.store._exp_seq += 1
        now = datetime.now(timezone.utc)
        rec = {
            "experience_id": self.store._exp_seq,
            "title": data["title"],
            "project_url": data["project_url"],
            "year": data["year"],
            "description": data["description"],
            "technologies": list(data.get("technologies", [])),
            "sort_order": data.get("sort_order", 0),
            "created_at": now,
            "updated_at": now,
        }
        self.store.experiences.append(rec)
        return copy.deepcopy(rec)

    async def update_experience(self, experience_id: int, data: dict) -> dict | None:
        item = next((e for e in self.store.experiences if e["experience_id"] == experience_id), None)
        if not item:
            return None
        item.update(
            {
                "title": data["title"],
                "project_url": data["project_url"],
                "year": data["year"],
                "description": data["description"],
                "technologies": list(data.get("technologies", [])),
                "sort_order": data.get("sort_order", 0),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return copy.deepcopy(item)

    async def delete_experience(self, experience_id: int) -> bool:
        before = len(self.store.experiences)
        self.store.experiences = [
            e for e in self.store.experiences if e["experience_id"] != experience_id
        ]
        return len(self.store.experiences) < before

    async def reorder_experiences(self, ids: list[int]) -> list[dict]:
        for sort_order, experience_id in enumerate(ids):
            for item in self.store.experiences:
                if item["experience_id"] == experience_id:
                    item["sort_order"] = sort_order
                    item["updated_at"] = datetime.now(timezone.utc)
        return await self.list_experiences()

    # --- Presentations ---
    async def list_presentations(self) -> list[dict]:
        return [
            copy.deepcopy(p)
            for p in sorted(
                self.store.presentations,
                key=lambda item: (item["sort_order"], item["presentation_id"]),
            )
        ]

    async def get_presentation(self, presentation_id: int) -> dict | None:
        item = next(
            (p for p in self.store.presentations if p["presentation_id"] == presentation_id), None
        )
        return copy.deepcopy(item) if item else None

    async def create_presentation(self, data: dict) -> dict:
        self.store._pres_seq += 1
        now = datetime.now(timezone.utc)
        rec = {
            "presentation_id": self.store._pres_seq,
            "name": data["name"],
            "event_type": data["event_type"],
            "description": data["description"],
            "image_url": data["image_url"],
            "sort_order": data.get("sort_order", 0),
            "created_at": now,
            "updated_at": now,
        }
        self.store.presentations.append(rec)
        return copy.deepcopy(rec)

    async def update_presentation(self, presentation_id: int, data: dict) -> dict | None:
        item = next(
            (p for p in self.store.presentations if p["presentation_id"] == presentation_id), None
        )
        if not item:
            return None
        item.update(
            {
                "name": data["name"],
                "event_type": data["event_type"],
                "description": data["description"],
                "image_url": data["image_url"],
                "sort_order": data.get("sort_order", 0),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return copy.deepcopy(item)

    async def delete_presentation(self, presentation_id: int) -> bool:
        before = len(self.store.presentations)
        self.store.presentations = [
            p for p in self.store.presentations if p["presentation_id"] != presentation_id
        ]
        return len(self.store.presentations) < before

    async def reorder_presentations(self, ids: list[int]) -> list[dict]:
        for sort_order, presentation_id in enumerate(ids):
            for item in self.store.presentations:
                if item["presentation_id"] == presentation_id:
                    item["sort_order"] = sort_order
                    item["updated_at"] = datetime.now(timezone.utc)
        return await self.list_presentations()


class FakeLandingSiteBuilder:
    def __init__(self):
        self.calls: list[tuple[str, object]] = []
        self.assets: dict[str, tuple[bytes, str]] = {}
        self.publish_error: Exception | None = None
        self.preview_error: Exception | None = None
        self.upload_error: Exception | None = None
        self.get_asset_error: Exception | None = None
        self.delete_asset_error: Exception | None = None
        self._published_before = False

    async def publish_page(self, snapshot: dict) -> BuiltPage:
        raise NotImplementedError

    async def delete_page(self, slug: str) -> None:
        raise NotImplementedError

    async def render_preview(self, snapshot: dict) -> str:
        raise NotImplementedError

    async def publish_landing(self, snapshot: dict) -> BuiltLanding:
        self.calls.append(("publish_landing", copy.deepcopy(snapshot)))
        if self.publish_error:
            raise self.publish_error
        created = not self._published_before
        self._published_before = True
        return BuiltLanding(
            public_url="https://misitio.com/landing/",
            checksum_sha256="a1b2c3d4" * 8,
            created=created,
        )

    async def render_landing_preview(
        self, snapshot: dict, asset_base_url: str | None = None
    ) -> str:
        self.calls.append(
            ("render_landing_preview", {"snapshot": copy.deepcopy(snapshot), "asset_base_url": asset_base_url})
        )
        if self.preview_error:
            raise self.preview_error
        return f"<!doctype html><html><body><h1>{snapshot['h1']}</h1></body></html>"

    async def upload_landing_asset(
        self, filename: str, content: bytes, content_type: str
    ) -> UploadedLandingAsset:
        self.calls.append(("upload_landing_asset", (filename, len(content), content_type)))
        if self.upload_error:
            raise self.upload_error
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "png"
        stored_name = f"uploaded-a1b2c3d4.{ext}"
        self.assets[stored_name] = (content, content_type)
        return UploadedLandingAsset(
            filename=stored_name,
            relative_url=f"assets/{stored_name}",
            public_url=f"https://misitio.com/landing/assets/{stored_name}",
            content_type=content_type,
            size_bytes=len(content),
        )

    async def get_landing_asset(self, filename: str) -> tuple[bytes, str]:
        self.calls.append(("get_landing_asset", filename))
        if self.get_asset_error:
            raise self.get_asset_error
        if filename not in self.assets:
            from app.services.ports.site_builder import BuilderNotFoundError

            raise BuilderNotFoundError("Asset no encontrado")
        return self.assets[filename]

    async def delete_landing_asset(self, filename: str) -> None:
        self.calls.append(("delete_landing_asset", filename))
        if self.delete_asset_error:
            raise self.delete_asset_error
        self.assets.pop(filename, None)


class TestLandingApiAndSlugIsolation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = InMemoryLandingStore()
        self.repo = FakeLandingRepository(self.store)
        self.tx = InMemoryLandingTxManager(self.store)
        self.builder = FakeLandingSiteBuilder()
        self.service = LandingService(self.repo, self.builder, self.tx)

        # Blog store for verifying reserved slug 'landing'
        self.blog_store = InMemoryStore()
        self.blog_tx = InMemoryTxManager(self.blog_store)
        self.blog_builder = FakeSiteBuilder()

        def override_controller() -> CoreController:
            admin_repo = FakeAdminRepo(self.blog_store)
            cat_repo = FakeCategoryRepo(self.blog_store)
            tpl_repo = FakeTemplateRepo(self.blog_store)
            draft_repo = FakeDraftRepo(self.blog_store)
            pub_repo = FakePublicationRepo(self.blog_store)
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
                    site_builder=self.blog_builder,
                    tx_manager=self.blog_tx,
                ),
            )

        app.dependency_overrides[get_landing_service] = lambda: self.service
        app.dependency_overrides[get_controller] = override_controller

        token = create_tokens(1, "admin@cms.com")["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}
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
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()

    async def test_reserved_slug_landing_rejected_for_blog_drafts(self):
        res = await self.client.post(
            "/api/v1/drafts",
            json={
                "title": "Intento de colisión",
                "slug": "landing",
                "meta_description": "Meta",
                "category_id": 1,
                "template_id": 1,
                "content_blocks": [{"type": "paragraph", "text": "Hola"}],
            },
            headers=self.headers,
        )
        self.assertEqual(res.status_code, 400)
        body = res.json()
        self.assertEqual(body["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(body["error"]["details"], [{"field": "slug", "issue": "reserved"}])

    async def test_admin_landing_endpoints_require_admin_jwt(self):
        res_unauth = await self.client.get("/api/v1/admin/landing")
        self.assertEqual(res_unauth.status_code, 401)
        self.assertEqual(res_unauth.json()["error"]["code"], "UNAUTHORIZED")

        res_forbidden = await self.client.get(
            "/api/v1/admin/landing", headers=self.non_admin_headers
        )
        self.assertEqual(res_forbidden.status_code, 403)
        self.assertEqual(res_forbidden.json()["error"]["code"], "FORBIDDEN")

    async def test_profile_update_and_full_get(self):
        res_initial = await self.client.get("/api/v1/admin/landing", headers=self.headers)
        self.assertEqual(res_initial.status_code, 200)
        initial_profile = res_initial.json()["profile"]
        self.assertEqual(initial_profile["hero_name"], "Javier Zárate")
        self.assertEqual(initial_profile["h1"], "")
        self.assertIsNone(initial_profile["avatar_image_url"])
        self.assertIsNone(initial_profile["avatar_preview_url"])
        self.assertEqual(initial_profile["hero_primary_cta"], DEFAULT_PRIMARY_CTA)
        self.assertEqual(initial_profile["hero_secondary_cta"], DEFAULT_SECONDARY_CTA)
        self.assertEqual(res_initial.json()["tools"], [])

        payload = {
            "hero_name": "Javier Zárate",
            "h1": "Desarrollador multiplataforma",
            "avatar_image_url": "assets/yo-1234abcd.jpg",
            "meta_description": "Portafolio y experiencia",
            "hero_segments": [
                {"text": "Desarrollo ", "accent": False},
                {"text": "arquitecturas web modernas", "accent": True},
                {"text": " enfocadas en claridad.", "accent": False},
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
            "about_paragraphs": [
                "Desarrollador backend y sistemas distribuidos.",
                "Apasionado por herramientas limpias.",
            ],
        }
        res_put = await self.client.put(
            "/api/v1/admin/landing/profile",
            json=payload,
            headers=self.headers,
        )
        self.assertEqual(res_put.status_code, 200)
        profile = res_put.json()
        self.assertEqual(profile["hero_name"], "Javier Zárate")
        self.assertEqual(profile["h1"], "Desarrollador multiplataforma")
        self.assertEqual(profile["avatar_image_url"], "assets/yo-1234abcd.jpg")
        self.assertEqual(
            profile["avatar_preview_url"],
            "http://testserver/api/v1/public/landing/assets/yo-1234abcd.jpg",
        )
        self.assertEqual(profile["hero_primary_cta"], payload["hero_primary_cta"])
        self.assertEqual(profile["hero_secondary_cta"], payload["hero_secondary_cta"])
        self.assertEqual(len(profile["hero_segments"]), 3)
        self.assertTrue(profile["hero_segments"][1]["accent"])
        self.assertEqual(len(profile["about_paragraphs"]), 2)
        self.assertEqual(self.store.profile["updated_by"], 1)

        # GET /admin/landing also returns absolute avatar_preview_url
        res_full = await self.client.get("/api/v1/admin/landing", headers=self.headers)
        self.assertEqual(res_full.status_code, 200)
        self.assertEqual(
            res_full.json()["profile"]["avatar_preview_url"],
            "http://testserver/api/v1/public/landing/assets/yo-1234abcd.jpg",
        )

        # Valid mailto external CTA and https avatar
        res_mailto = await self.client.put(
            "/api/v1/admin/landing/profile",
            json={
                **payload,
                "avatar_image_url": "https://cdn.ejemplo.com/avatar.jpg",
                "hero_secondary_cta": {
                    "label": "Contacto",
                    "target_type": "external",
                    "target": "mailto:elbuenjavizarate@gmail.com",
                },
            },
            headers=self.headers,
        )
        self.assertEqual(res_mailto.status_code, 200)
        self.assertEqual(
            res_mailto.json()["avatar_preview_url"],
            "https://cdn.ejemplo.com/avatar.jpg",
        )

        # Validation rejections -> 400 VALIDATION_ERROR
        invalid_payloads = [
            {**payload, "unexpected": True},
            {**payload, "avatar_image_url": "data:image/jpeg;base64,/9j/4AAQSkZJRg=="},
            {**payload, "avatar_image_url": "http://example.com/yo.jpg"},
            {**payload, "avatar_image_url": "javascript:alert(1)"},
            {**payload, "avatar_image_url": "assets/../yo.jpg"},
            {
                **payload,
                "hero_primary_cta": {
                    "label": "Mal",
                    "target_type": "section",
                    "target": "#invalida",
                },
            },
            {
                **payload,
                "hero_secondary_cta": {
                    "label": "XSS",
                    "target_type": "external",
                    "target": "javascript:alert(1)",
                },
            },
            {
                **payload,
                "hero_secondary_cta": {
                    "label": "Mal correo",
                    "target_type": "external",
                    "target": "mailto:no-es-correo",
                },
            },
            {**payload, "hero_name": "   "},
        ]
        for bad_payload in invalid_payloads:
            res_bad = await self.client.put(
                "/api/v1/admin/landing/profile",
                json=bad_payload,
                headers=self.headers,
            )
            self.assertEqual(res_bad.status_code, 400)
            self.assertEqual(res_bad.json()["error"]["code"], "VALIDATION_ERROR")

    async def test_mock_landing_repository_defaults_and_update(self):
        mock_repo = MockLandingRepository()
        profile = await mock_repo.get_profile()
        self.assertEqual(profile["hero_name"], "Javier Zárate")
        self.assertIsNone(profile["avatar_image_url"])
        self.assertEqual(profile["hero_primary_cta"], DEFAULT_PRIMARY_CTA)
        self.assertEqual(profile["hero_secondary_cta"], DEFAULT_SECONDARY_CTA)

    async def test_tools_crud_reorder_and_base64_rejection(self):
        # Reject data: URL
        res_b64 = await self.client.post(
            "/api/v1/admin/landing/tools",
            json={
                "name": "Python",
                "image_url": "data:image/jpeg;base64,/9j/4AAQSkZJRg==",
            },
            headers=self.headers,
        )
        self.assertEqual(res_b64.status_code, 400)
        self.assertEqual(res_b64.json()["error"]["code"], "VALIDATION_ERROR")

        # Reject path traversal and http://
        for bad_url in (
            "assets/../secret.png",
            "http://example.com/logo.png",
            "javascript:alert(1)",
        ):
            res_bad = await self.client.post(
                "/api/v1/admin/landing/tools",
                json={"name": "Bad", "image_url": bad_url},
                headers=self.headers,
            )
            self.assertEqual(res_bad.status_code, 400)

        # Create 2 tools (relative asset + https)
        t1 = await self.client.post(
            "/api/v1/admin/landing/tools",
            json={"name": "Python", "image_url": "assets/python-a1b2c3d4.webp", "sort_order": 0},
            headers=self.headers,
        )
        self.assertEqual(t1.status_code, 201)
        t1_data = t1.json()
        self.assertEqual(
            t1_data["preview_url"],
            "http://testserver/api/v1/public/landing/assets/python-a1b2c3d4.webp",
        )

        t2 = await self.client.post(
            "/api/v1/admin/landing/tools",
            json={"name": "Docker", "image_url": "https://cdn.ejemplo.com/docker.svg", "sort_order": 1},
            headers=self.headers,
        )
        self.assertEqual(t2.status_code, 201)
        t2_data = t2.json()
        self.assertEqual(t2_data["preview_url"], "https://cdn.ejemplo.com/docker.svg")

        # Update tool 1
        upd = await self.client.put(
            f"/api/v1/admin/landing/tools/{t1_data['tool_id']}",
            json={"name": "Python 3.12", "image_url": "assets/python-a1b2c3d4.webp", "sort_order": 0},
            headers=self.headers,
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["name"], "Python 3.12")
        self.assertEqual(
            upd.json()["preview_url"],
            "http://testserver/api/v1/public/landing/assets/python-a1b2c3d4.webp",
        )

        # Reorder [t2, t1]
        reordered = await self.client.patch(
            "/api/v1/admin/landing/tools/reorder",
            json={"ids": [t2_data["tool_id"], t1_data["tool_id"]]},
            headers=self.headers,
        )
        self.assertEqual(reordered.status_code, 200)
        self.assertEqual(
            [item["tool_id"] for item in reordered.json()],
            [t2_data["tool_id"], t1_data["tool_id"]],
        )
        self.assertEqual([item["sort_order"] for item in reordered.json()], [0, 1])
        self.assertEqual(
            reordered.json()[1]["preview_url"],
            "http://testserver/api/v1/public/landing/assets/python-a1b2c3d4.webp",
        )

        # Reorder duplicate rejected
        dup_reorder = await self.client.patch(
            "/api/v1/admin/landing/tools/reorder",
            json={"ids": [t1_data["tool_id"], t1_data["tool_id"]]},
            headers=self.headers,
        )
        self.assertEqual(dup_reorder.status_code, 400)

        # Delete tool 1
        deleted = await self.client.delete(
            f"/api/v1/admin/landing/tools/{t1_data['tool_id']}",
            headers=self.headers,
        )
        self.assertEqual(deleted.status_code, 204)

        # Deleting again -> 404
        deleted_again = await self.client.delete(
            f"/api/v1/admin/landing/tools/{t1_data['tool_id']}",
            headers=self.headers,
        )
        self.assertEqual(deleted_again.status_code, 404)

    async def test_experiences_crud_reorder_and_validation(self):
        # Reject non-https project_url
        res_bad_url = await self.client.post(
            "/api/v1/admin/landing/experiences",
            json={
                "title": "Proyecto",
                "project_url": "http://github.com/test/repo",
                "year": "2026",
                "description": "Desc",
                "technologies": ["FastAPI"],
            },
            headers=self.headers,
        )
        self.assertEqual(res_bad_url.status_code, 400)

        # Reject empty technology tag
        res_bad_tag = await self.client.post(
            "/api/v1/admin/landing/experiences",
            json={
                "title": "Proyecto",
                "project_url": "https://github.com/test/repo",
                "year": "2026",
                "description": "Desc",
                "technologies": ["FastAPI", "   "],
            },
            headers=self.headers,
        )
        self.assertEqual(res_bad_tag.status_code, 400)

        # Create 2 experiences
        e1 = await self.client.post(
            "/api/v1/admin/landing/experiences",
            json={
                "title": "CMS Distribuido",
                "project_url": "https://github.com/intjaviZ/core-api",
                "year": "2026",
                "description": "Arquitectura hexagonal en FastAPI",
                "technologies": ["FastAPI", "PostgreSQL", "GraphQL"],
            },
            headers=self.headers,
        )
        self.assertEqual(e1.status_code, 201)
        e1_id = e1.json()["experience_id"]

        e2 = await self.client.post(
            "/api/v1/admin/landing/experiences",
            json={
                "title": "Metrics Engine",
                "project_url": "https://github.com/intjaviZ/metrics-api",
                "year": "2025",
                "description": "Motor de analítica sin cookies",
                "technologies": ["MongoDB", "Strawberry"],
            },
            headers=self.headers,
        )
        self.assertEqual(e2.status_code, 201)
        e2_id = e2.json()["experience_id"]

        # Update
        upd = await self.client.put(
            f"/api/v1/admin/landing/experiences/{e1_id}",
            json={
                "title": "CMS Headless Distribuido",
                "project_url": "https://github.com/intjaviZ/core-api",
                "year": "2026",
                "description": "Descripción actualizada",
                "technologies": ["FastAPI", "PostgreSQL"],
                "sort_order": 0,
            },
            headers=self.headers,
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["title"], "CMS Headless Distribuido")

        # Reorder
        reordered = await self.client.patch(
            "/api/v1/admin/landing/experiences/reorder",
            json={"ids": [e2_id, e1_id]},
            headers=self.headers,
        )
        self.assertEqual(reordered.status_code, 200)
        self.assertEqual([item["experience_id"] for item in reordered.json()], [e2_id, e1_id])

        # Delete
        del_res = await self.client.delete(
            f"/api/v1/admin/landing/experiences/{e1_id}",
            headers=self.headers,
        )
        self.assertEqual(del_res.status_code, 204)

    async def test_presentations_crud_reorder_and_base64_rejection(self):
        # Reject Base64
        bad = await self.client.post(
            "/api/v1/admin/landing/presentations",
            json={
                "name": "Charla",
                "event_type": "Conferencia",
                "description": "Desc",
                "image_url": "data:image/png;base64,iVBORw0KGgo=",
            },
            headers=self.headers,
        )
        self.assertEqual(bad.status_code, 400)

        p1 = await self.client.post(
            "/api/v1/admin/landing/presentations",
            json={
                "name": "Arquitectura Hexagonal",
                "event_type": "Conferencia",
                "description": "Puertos y adaptadores en Python",
                "image_url": "assets/charla-1234abcd.jpg",
            },
            headers=self.headers,
        )
        self.assertEqual(p1.status_code, 201)
        p1_data = p1.json()
        self.assertEqual(
            p1_data["preview_url"],
            "http://testserver/api/v1/public/landing/assets/charla-1234abcd.jpg",
        )

        p2 = await self.client.post(
            "/api/v1/admin/landing/presentations",
            json={
                "name": "Taller FastAPI",
                "event_type": "Taller",
                "description": "APIs productivas",
                "image_url": "https://cdn.ejemplo.com/taller.png",
            },
            headers=self.headers,
        )
        self.assertEqual(p2.status_code, 201)
        p2_id = p2.json()["presentation_id"]

        upd = await self.client.put(
            f"/api/v1/admin/landing/presentations/{p1_data['presentation_id']}",
            json={
                "name": "Arquitectura Hexagonal v2",
                "event_type": "Ponencia",
                "description": "Actualizada",
                "image_url": "assets/charla-1234abcd.jpg",
                "sort_order": 0,
            },
            headers=self.headers,
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["event_type"], "Ponencia")
        self.assertEqual(
            upd.json()["preview_url"],
            "http://testserver/api/v1/public/landing/assets/charla-1234abcd.jpg",
        )

        reordered = await self.client.patch(
            "/api/v1/admin/landing/presentations/reorder",
            json={"ids": [p2_id, p1_data["presentation_id"]]},
            headers=self.headers,
        )
        self.assertEqual(reordered.status_code, 200)
        self.assertEqual(
            [item["presentation_id"] for item in reordered.json()],
            [p2_id, p1_data["presentation_id"]],
        )
        self.assertEqual(
            reordered.json()[1]["preview_url"],
            "http://testserver/api/v1/public/landing/assets/charla-1234abcd.jpg",
        )

        del_res = await self.client.delete(
            f"/api/v1/admin/landing/presentations/{p2_id}",
            headers=self.headers,
        )
        self.assertEqual(del_res.status_code, 204)


if __name__ == "__main__":
    unittest.main()
