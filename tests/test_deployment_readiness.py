import unittest
from pathlib import Path
from types import SimpleNamespace

from app.core.config import ConfigurationError, get_cors_origins, get_enable_docs, load_settings
from app.routes.landing_routes import _resolve_public_base_url
from scripts.seed_admin import load_admin_seed_config
from scripts.seed_all import parse_seed_categories


class TestDeploymentReadiness(unittest.TestCase):
    def test_cors_origins_and_docs_defaults_by_env(self):
        self.assertEqual(get_cors_origins({}), ["http://localhost:5173"])
        self.assertEqual(
            get_cors_origins(
                {
                    "CORS_ORIGINS": "https://jazcream-cms.vercel.app/, https://jazcream.ddns.net/ , https://jazcream-cms.vercel.app"
                }
            ),
            ["https://jazcream-cms.vercel.app", "https://jazcream.ddns.net"],
        )
        self.assertEqual(get_cors_origins({"APP_ENV": "production"}), [])
        self.assertTrue(get_enable_docs({"APP_ENV": "development"}))
        self.assertFalse(get_enable_docs({"APP_ENV": "production"}))
        self.assertTrue(get_enable_docs({"APP_ENV": "production", "ENABLE_DOCS": "true"}))

    def test_production_settings_require_secrets_db_and_cors(self):
        valid_prod_env = {
            "APP_ENV": "production",
            "DATA_BASE": "postgresql://cms:secret@127.0.0.1:5432/cms_core_db",
            "JWT_SECRET_KEY": "a" * 64,
            "CORS_ORIGINS": "https://jazcream-cms.vercel.app,https://jazcream.ddns.net",
            "PUBLIC_API_BASE_URL": "https://api-jazcream.ddns.net/",
            "PUBLIC_SITE_URL": "https://jazcream.ddns.net/",
            "BUILDER_BASE_URL": "http://10.0.1.20:8001/",
            "METRICS_API_URL": "http://10.0.1.20:8002/graphql",
            "METRICS_API_KEY": "super-secret-internal-key",
            "METRICS_ENABLED": "true",
        }
        settings = load_settings(valid_prod_env)
        self.assertEqual(settings.app_env, "production")
        self.assertEqual(settings.public_api_base_url, "https://api-jazcream.ddns.net")
        self.assertEqual(settings.public_site_url, "https://jazcream.ddns.net")
        self.assertEqual(settings.builder_base_url, "http://10.0.1.20:8001")
        self.assertFalse(settings.enable_docs)

        # Falta JWT_SECRET_KEY segura
        bad_jwt = {**valid_prod_env, "JWT_SECRET_KEY": "change-me-short"}
        with self.assertRaises(ConfigurationError):
            load_settings(bad_jwt)

        # Falta DATA_BASE
        no_db = {k: v for k, v in valid_prod_env.items() if k != "DATA_BASE"}
        with self.assertRaises(ConfigurationError):
            load_settings(no_db)

        # Falta CORS_ORIGINS
        no_cors = {k: v for k, v in valid_prod_env.items() if k != "CORS_ORIGINS"}
        with self.assertRaises(ConfigurationError):
            load_settings(no_cors)

        # Falta METRICS_API_KEY con métricas habilitadas
        no_metrics_key = {k: v for k, v in valid_prod_env.items() if k != "METRICS_API_KEY"}
        with self.assertRaises(ConfigurationError):
            load_settings(no_metrics_key)

    def test_resolve_public_base_url_priority(self):
        # 1. Prioridad a PUBLIC_API_BASE_URL configurado en app.state
        req_configured = SimpleNamespace(
            app=SimpleNamespace(
                state=SimpleNamespace(public_api_base_url="https://api-jazcream.ddns.net/")
            ),
            headers={"x-forwarded-proto": "http", "x-forwarded-host": "internal:8000"},
            base_url="http://127.0.0.1:8000/",
        )
        self.assertEqual(
            _resolve_public_base_url(req_configured), "https://api-jazcream.ddns.net"
        )

        # 2. Respaldo con cabeceras X-Forwarded-* de Nginx
        req_forwarded = SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace(public_api_base_url=None)),
            headers={"x-forwarded-proto": "https", "x-forwarded-host": "api-jazcream.ddns.net"},
            base_url="http://127.0.0.1:8000/",
        )
        self.assertEqual(
            _resolve_public_base_url(req_forwarded), "https://api-jazcream.ddns.net"
        )

        # 3. Respaldo local con request.base_url
        req_local = SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace()),
            headers={},
            base_url="http://127.0.0.1:8000/",
        )
        self.assertEqual(_resolve_public_base_url(req_local), "http://127.0.0.1:8000")

    def test_seed_admin_reads_from_env_and_validates(self):
        name, email, password = load_admin_seed_config(
            {
                "SEED_ADMIN_NAME": "Javier Zárate",
                "SEED_ADMIN_EMAIL": "ElBuenJaviZarate@Gmail.com",
                "SEED_ADMIN_PASSWORD": "MiPasswordSegura123",
            }
        )
        self.assertEqual(name, "Javier Zárate")
        self.assertEqual(email, "elbuenjavizarate@gmail.com")
        self.assertEqual(password, "MiPasswordSegura123")

        with self.assertRaises(ValueError):
            load_admin_seed_config(
                {
                    "SEED_ADMIN_NAME": "Javier Zárate",
                    "SEED_ADMIN_EMAIL": "elbuenjavizarate@gmail.com",
                    "SEED_ADMIN_PASSWORD": "",
                }
            )

        with self.assertRaises(ValueError):
            load_admin_seed_config(
                {
                    "SEED_ADMIN_NAME": "Javier Zárate",
                    "SEED_ADMIN_EMAIL": "elbuenjavizarate@gmail.com",
                    "SEED_ADMIN_PASSWORD": "short",
                }
            )

    def test_parse_seed_categories(self):
        parsed = parse_seed_categories(
            "IA:inteligencia-artificial:Agentes y LLMs|Web:desarrollo-web"
        )
        self.assertEqual(
            parsed,
            [
                {
                    "name": "IA",
                    "slug": "inteligencia-artificial",
                    "description": "Agentes y LLMs",
                },
                {
                    "name": "Web",
                    "slug": "desarrollo-web",
                    "description": None,
                },
            ],
        )
        self.assertEqual(parse_seed_categories(""), [])
        with self.assertRaises(ValueError):
            parse_seed_categories("NombreSinSlug")
        with self.assertRaises(ValueError):
            parse_seed_categories("Nombre:Slug Invalido!")

    def test_migrations_and_requirements_files_are_clean(self):
        root = Path(__file__).resolve().parent.parent
        migrations_dir = root / "migrations"
        for name in (
            "000_initial_schema_up.sql",
            "000_initial_schema_down.sql",
            "001_builder_integration_up.sql",
            "002_landing_cms_up.sql",
            "003_landing_hero_enhancements_up.sql",
        ):
            self.assertTrue((migrations_dir / name).is_file(), f"Falta {name}")

        req_text = (root / "requirements.txt").read_text(encoding="utf-8")
        self.assertNotIn("typing==", req_text)
        self.assertNotIn("dotenv==", req_text)
        self.assertNotIn("\r\n", req_text)


if __name__ == "__main__":
    unittest.main()
