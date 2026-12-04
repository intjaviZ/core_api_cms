from datetime import datetime, timezone
import unittest

from app.integrations.builder.snapshot import (
    build_preview_snapshot,
    build_publication_snapshot,
)


class TestSnapshotMapper(unittest.TestCase):
    def setUp(self):
        self.category = {
            "category_id": 1,
            "name": "Tecnología",
            "slug": "tecnologia",
            "description": "Artículos tech",
        }
        self.template_config = {
            "regions": ["site_header", "article_header", "content", "site_footer"],
            "theme": {"font": "sans", "accent": "#4f35d2", "max_width": "medium"},
        }
        self.blocks = [
            {"type": "header", "level": 2, "text": "Bienvenidos al blog", "extra": "ignorar"},
            {"type": "paragraph", "text": "Este es un proyecto universitario.", "id": 99},
            {"type": "image", "url": "https://misitio.com/img/logo.png", "alt": "Logo del blog"},
            {"type": "quote", "text": "Escribir es pensar."},
            {"type": "code", "language": "python", "code": "print('hola')"},
        ]

    def test_1_full_publication_and_preview_snapshots_match_contract_without_extra_fields(self):
        publication = {
            "publication_id": 10,
            "slug": "mi-primera-entrada",
            "title": "Mi primera entrada",
            "meta_description": "Primer post del blog",
            "category_id": 1,
            "template_id": 2,
            "status": "PUBLISHED",
            "public_url": "https://misitio.com/mi-primera-entrada/",
            "published_at": datetime(2026, 10, 13, 10, 0, 0, tzinfo=timezone.utc),
            "archived_at": None,
            "frozen_template": self.template_config,
            "published_by_name": "Admin Demo",
            "content_blocks": self.blocks,
        }

        snap = build_publication_snapshot(publication, self.category, publication["published_by_name"])
        self.assertEqual(
            snap,
            {
                "slug": "mi-primera-entrada",
                "title": "Mi primera entrada",
                "meta_description": "Primer post del blog",
                "category": {"name": "Tecnología", "slug": "tecnologia"},
                "author": "Admin Demo",
                "published_at": "2026-10-13T10:00:00Z",
                "template": self.template_config,
                "blocks": [
                    {"type": "header", "level": 2, "text": "Bienvenidos al blog"},
                    {"type": "paragraph", "text": "Este es un proyecto universitario."},
                    {"type": "image", "url": "https://misitio.com/img/logo.png", "alt": "Logo del blog"},
                    {"type": "quote", "text": "Escribir es pensar."},
                    {"type": "code", "language": "python", "code": "print('hola')"},
                ],
            },
        )
        for forbidden in ("publication_id", "category_id", "template_id", "status", "archived_at", "public_url"):
            self.assertNotIn(forbidden, snap)

        draft = {
            "draft_id": 5,
            "slug": "mi-primera-entrada",
            "title": "Mi primera entrada",
            "meta_description": "Primer post del blog",
            "category_id": 1,
            "template_id": 2,
            "content_blocks": self.blocks,
            "created_at": datetime(2026, 10, 12, 10, 0, 0, tzinfo=timezone.utc),
            "updated_at": datetime(2026, 10, 13, 9, 0, 0, tzinfo=timezone.utc),
        }
        preview = build_preview_snapshot(draft, self.category, self.template_config, "Admin Demo")
        self.assertNotIn("draft_id", preview)
        self.assertNotIn("published_at", preview)
        self.assertEqual(preview["blocks"], snap["blocks"])
        self.assertEqual(preview["author"], "Admin Demo")

    def test_2_header_defaults_level_2_author_omitted_if_null_published_at_ends_with_z(self):
        publication = {
            "slug": "post-sin-autor",
            "title": "Post sin autor",
            "meta_description": "Meta",
            "published_at": datetime(2026, 10, 13, 12, 30, 0, tzinfo=timezone.utc),
            "frozen_template": self.template_config,
            "published_by_name": None,
            "content_blocks": [
                {"type": "header", "text": "Sin level"},
                {"type": "code", "code": "echo ok"},
            ],
        }
        snap = build_publication_snapshot(publication, self.category, None)
        self.assertNotIn("author", snap)
        self.assertTrue(snap["published_at"].endswith("Z"))
        self.assertEqual(snap["blocks"][0], {"type": "header", "level": 2, "text": "Sin level"})
        self.assertEqual(snap["blocks"][1], {"type": "code", "code": "echo ok"})
        self.assertNotIn("language", snap["blocks"][1])

    def test_3_preview_uses_current_template_config_and_publication_uses_frozen_template(self):
        frozen_cfg = {
            "regions": ["article_header", "content"],
            "theme": {"font": "serif", "accent": "#112233", "max_width": "narrow"},
        }
        current_cfg = {
            "regions": ["site_header", "article_header", "content", "site_footer"],
            "theme": {"font": "mono", "accent": "#ff0000", "max_width": "wide"},
        }
        draft = {
            "slug": "borrador-tema",
            "title": "Borrador",
            "meta_description": "Meta",
            "content_blocks": [{"type": "paragraph", "text": "Hola"}],
        }
        publication = {
            "slug": "pub-tema",
            "title": "Publicado",
            "meta_description": "Meta",
            "published_at": datetime(2026, 10, 13, 10, 0, 0, tzinfo=timezone.utc),
            "frozen_template": frozen_cfg,
            "published_by_name": "Admin",
            "content_blocks": [{"type": "paragraph", "text": "Hola"}],
        }

        preview_snap = build_preview_snapshot(draft, self.category, current_cfg, "Admin")
        pub_snap = build_publication_snapshot(publication, self.category)

        self.assertNotIn("published_at", preview_snap)
        self.assertEqual(preview_snap["template"], current_cfg)
        self.assertEqual(pub_snap["template"], frozen_cfg)


if __name__ == "__main__":
    unittest.main()
