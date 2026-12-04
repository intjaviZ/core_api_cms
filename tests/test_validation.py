import unittest
from pydantic import ValidationError

from app.core.config import ConfigurationError, load_settings
from app.schemas.models import DraftIn, RESERVED_SLUGS


class TestConfigAndValidation(unittest.TestCase):
    def _base_draft_payload(self, **overrides):
        data = {
            "title": "Mi entrada",
            "slug": "mi-entrada",
            "meta_description": "Descripción breve",
            "category_id": 1,
            "template_id": 1,
            "content_blocks": [
                {"type": "header", "text": "Subtítulo", "level": 3},
                {"type": "paragraph", "text": "Contenido"},
                {"type": "code", "code": "print('hola')", "language": "python"},
            ],
        }
        data.update(overrides)
        return data

    def test_config_requires_builder_base_url(self):
        with self.assertRaises(ConfigurationError) as ctx:
            load_settings({})
        self.assertIn("BUILDER_BASE_URL", str(ctx.exception))

    def test_config_strips_trailing_slash_and_defaults_timeout(self):
        settings = load_settings({"BUILDER_BASE_URL": "http://127.0.0.1:8001/"})
        self.assertEqual(settings.builder_base_url, "http://127.0.0.1:8001")
        self.assertEqual(settings.builder_timeout_seconds, 10.0)

    def test_accepts_code_and_header_with_level(self):
        draft = DraftIn(**self._base_draft_payload())
        self.assertEqual(draft.content_blocks[0].level, 3)
        self.assertEqual(draft.content_blocks[2].type, "code")
        self.assertEqual(draft.content_blocks[2].language, "python")

    def test_header_defaults_level_to_2(self):
        draft = DraftIn(
            **self._base_draft_payload(
                content_blocks=[{"type": "header", "text": "Sin nivel"}]
            )
        )
        self.assertEqual(draft.content_blocks[0].level, 2)

    def test_header_rejects_invalid_level(self):
        for bad_level in (1, 5):
            with self.assertRaises(ValidationError):
                DraftIn(
                    **self._base_draft_payload(
                        content_blocks=[{"type": "header", "text": "Mal", "level": bad_level}]
                    )
                )

    def test_rejects_list_block(self):
        with self.assertRaises(ValidationError) as ctx:
            DraftIn(
                **self._base_draft_payload(
                    content_blocks=[{"type": "list", "items": ["uno"], "ordered": False}]
                )
            )
        errors = ctx.exception.errors()
        self.assertTrue(any("content_blocks" in str(err["loc"]) for err in errors))

    def test_rejects_non_https_image_and_invalid_code_language(self):
        with self.assertRaises(ValidationError):
            DraftIn(
                **self._base_draft_payload(
                    content_blocks=[{"type": "image", "url": "http://example.com/a.png", "alt": ""}]
                )
            )
        with self.assertRaises(ValidationError):
            DraftIn(
                **self._base_draft_payload(
                    content_blocks=[{"type": "code", "code": "x = 1", "language": "bad lang!"}]
                )
            )

    def test_rejects_reserved_slugs(self):
        self.assertIn("landing", RESERVED_SLUGS)
        for slug in RESERVED_SLUGS:
            with self.subTest(slug=slug):
                with self.assertRaises(ValidationError) as ctx:
                    DraftIn(**self._base_draft_payload(slug=slug))
                errors = ctx.exception.errors()
                self.assertEqual(errors[0]["loc"], ("slug",))
                self.assertEqual(errors[0]["msg"], "reserved")

    def test_allows_incomplete_draft_empty_text(self):
        draft = DraftIn(
            **self._base_draft_payload(
                content_blocks=[{"type": "paragraph", "text": ""}]
            )
        )
        self.assertEqual(draft.content_blocks[0].text, "")


if __name__ == "__main__":
    unittest.main()
