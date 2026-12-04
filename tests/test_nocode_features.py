import unittest
import httpx

from app.controllers.core_controllers import CoreController
from app.core.dependencies import get_controller
from app.core.security import create_tokens
from app.integrations.builder.snapshot import (
    build_theme_override_css,
    extract_template_config_from_css,
    inject_theme_css,
)
from app.main import app
from app.schemas.models import MAX_DATA_IMAGE_CHARS
from app.services.core_services import (
    AuthService,
    CategoryService,
    ContentService,
    TemplateService,
)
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

TINY_PNG_DATA_URI = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class TestNoCodeFeatures(unittest.IsolatedAsyncioTestCase):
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

    def _draft_payload(self, slug: str, blocks: list[dict]) -> dict:
        return {
            "title": "Entrada no-code",
            "slug": slug,
            "meta_description": "Descripción de prueba",
            "category_id": 1,
            "template_id": 1,
            "content_blocks": blocks,
        }

    async def test_theme_block_position_and_uniqueness_validation(self):
        # Theme at index 1 -> 400 invalid_position
        res_pos = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "theme-mal-ubicado",
                [
                    {"type": "paragraph", "text": "Hola"},
                    {"type": "theme", "accent": "#112233"},
                ],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_pos.status_code, 400)
        self.assertEqual(res_pos.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(res_pos.json()["error"]["details"][0]["issue"], "invalid_position")

        # Two theme blocks -> 400 invalid_position
        res_dup = await self.client.put(
            "/api/v1/drafts/1",
            json=self._draft_payload(
                "theme-duplicado",
                [
                    {"type": "theme", "accent": "#112233"},
                    {"type": "theme", "accent": "#445566"},
                    {"type": "paragraph", "text": "Hola"},
                ],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_dup.status_code, 400)
        self.assertEqual(res_dup.json()["error"]["details"][0]["issue"], "invalid_position")

    async def test_theme_only_draft_cannot_be_previewed_or_published(self):
        res_create = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "solo-theme",
                [{"type": "theme", "font": "humanist", "accent": "#123456"}],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_create.status_code, 201)
        draft_id = res_create.json()["draft_id"]

        res_prev = await self.client.get(
            f"/api/v1/drafts/{draft_id}/preview", headers=self.headers
        )
        self.assertEqual(res_prev.status_code, 400)
        self.assertEqual(
            res_prev.json()["error"]["details"],
            [{"field": "content_blocks", "issue": "min_items_1"}],
        )

        res_pub = await self.client.post(
            f"/api/v1/drafts/{draft_id}/publish", headers=self.headers
        )
        self.assertEqual(res_pub.status_code, 400)
        self.assertEqual(
            res_pub.json()["error"]["details"],
            [{"field": "content_blocks", "issue": "min_items_1"}],
        )
        self.assertEqual(self.builder.calls, [])

    async def test_theme_block_preview_publish_and_restore_behavior(self):
        theme_blk = {
            "type": "theme",
            "font": "classic",
            "accent": "#224466",
            "secondary_color": "#aa5500",
            "max_width": "narrow",
            "text_align": "justify",
            "image_shape": "framed",
            "quote_style": "editorial",
            "code_style": "dark",
        }
        res_create = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "con-theme-completo",
                [
                    theme_blk,
                    {"type": "header", "level": 2, "text": "Título"},
                    {"type": "paragraph", "text": "Texto del artículo."},
                ],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_create.status_code, 201)
        draft_id = res_create.json()["draft_id"]

        # Preview: Builder receives only content blocks & mapped theme, HTML gets injected CSS
        res_prev = await self.client.get(
            f"/api/v1/drafts/{draft_id}/preview", headers=self.headers
        )
        self.assertEqual(res_prev.status_code, 200)
        op, prev_snap = self.builder.calls[-1]
        self.assertEqual(op, "render_preview")
        self.assertTrue(all(b["type"] != "theme" for b in prev_snap["blocks"]))
        self.assertEqual(len(prev_snap["blocks"]), 2)
        self.assertEqual(prev_snap["template"]["theme"]["font"], "serif")
        self.assertEqual(prev_snap["template"]["theme"]["accent"], "#224466")
        self.assertEqual(prev_snap["template"]["theme"]["max_width"], "narrow")
        self.assertIn("--secondary: #aa5500;", res_prev.text)
        self.assertIn("--text-align: justify;", res_prev.text)
        self.assertIn("border-top: 2px solid var(--secondary);", res_prev.text)
        self.assertIn("background: #181d29;", res_prev.text)

        # Publish: publication preserves theme block at index 0, Builder receives only content blocks
        res_pub = await self.client.post(
            f"/api/v1/drafts/{draft_id}/publish", headers=self.headers
        )
        self.assertEqual(res_pub.status_code, 201)
        pub = res_pub.json()
        self.assertEqual(pub["content_blocks"][0]["type"], "theme")
        self.assertEqual(pub["content_blocks"][0]["font"], "classic")

        op, pub_snap = self.builder.calls[-1]
        self.assertEqual(op, "publish_page")
        self.assertTrue(all(b["type"] != "theme" for b in pub_snap["blocks"]))
        self.assertEqual(pub_snap["template"]["theme"]["accent"], "#224466")

        # Archive & Restore preserve theme block and strip it for Builder
        pub_id = pub["publication_id"]
        await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "ARCHIVED"},
            headers=self.headers,
        )
        res_rest = await self.client.patch(
            f"/api/v1/publications/{pub_id}",
            json={"status": "PUBLISHED"},
            headers=self.headers,
        )
        self.assertEqual(res_rest.status_code, 200)
        self.assertEqual(res_rest.json()["content_blocks"][0]["type"], "theme")
        op, rest_snap = self.builder.calls[-1]
        self.assertEqual(op, "publish_page")
        self.assertTrue(all(b["type"] != "theme" for b in rest_snap["blocks"]))
        self.assertEqual(rest_snap["template"]["theme"]["font"], "serif")

    async def test_image_block_data_uri_and_empty_draft_url(self):
        # Draft allows empty image url while editing, but publish rejects it
        res_empty = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "img-vacia",
                [{"type": "image", "url": "", "alt": "pendiente"}],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_empty.status_code, 201)
        draft_empty_id = res_empty.json()["draft_id"]

        res_pub_empty = await self.client.post(
            f"/api/v1/drafts/{draft_empty_id}/publish", headers=self.headers
        )
        self.assertEqual(res_pub_empty.status_code, 400)
        self.assertEqual(self.builder.calls, [])

        # Draft & Publish accept valid base64 Data URI image
        res_data = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "img-data-uri",
                [{"type": "image", "url": TINY_PNG_DATA_URI, "alt": "pixel"}],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_data.status_code, 201)
        draft_data_id = res_data.json()["draft_id"]

        res_pub_data = await self.client.post(
            f"/api/v1/drafts/{draft_data_id}/publish", headers=self.headers
        )
        self.assertEqual(res_pub_data.status_code, 201)
        self.assertEqual(res_pub_data.json()["content_blocks"][0]["url"], TINY_PNG_DATA_URI)

        # Rejects invalid scheme & oversized data URI
        res_bad = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "img-mala",
                [{"type": "image", "url": "data:text/html;base64,AAAA", "alt": ""}],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertEqual(res_bad.json()["error"]["details"][0]["issue"], "invalid_format")

        oversized = "data:image/png;base64," + ("A" * (MAX_DATA_IMAGE_CHARS + 10))
        res_big = await self.client.post(
            "/api/v1/drafts",
            json=self._draft_payload(
                "img-grande",
                [{"type": "image", "url": oversized, "alt": ""}],
            ),
            headers=self.headers,
        )
        self.assertEqual(res_big.status_code, 400)
        self.assertEqual(res_big.json()["error"]["details"][0]["issue"], "invalid_format")

    async def test_short_error_codes_and_template_css_config_extraction(self):
        # Missing required field -> "required"
        res_missing = await self.client.post(
            "/api/v1/drafts",
            json={"slug": "sin-titulo"},
            headers=self.headers,
        )
        self.assertEqual(res_missing.status_code, 400)
        issues = {d["field"]: d["issue"] for d in res_missing.json()["error"]["details"]}
        self.assertEqual(issues.get("title"), "required")

        # Template cms-config extraction
        css = '/* cms-config:{"regions":["article_header","content"],"font":"humanist","accent":"#0f766e","max_width":"wide"} */ body{}'
        parsed = extract_template_config_from_css(css)
        self.assertEqual(parsed["regions"], ["article_header", "content"])
        self.assertEqual(
            parsed["theme"],
            {"font": "sans", "accent": "#0f766e", "max_width": "wide"},
        )
        self.assertIsNone(extract_template_config_from_css("body { color: red; }"))

        # CSS injection places style right before </head>
        html = "<!doctype html><html><head><title>T</title></head><body>Hi</body></html>"
        out = inject_theme_css(html, {"type": "theme", "accent": "#112233", "image_shape": "pill"})
        self.assertIn("--secondary: #112233;", out)
        self.assertIn("border-radius: 1.35rem;", out)
        self.assertLess(out.index("</style>"), out.index("</head>"))
        self.assertEqual(build_theme_override_css(None), "")


if __name__ == "__main__":
    unittest.main()
