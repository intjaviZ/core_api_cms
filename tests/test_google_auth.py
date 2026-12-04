from datetime import datetime, timezone
import json
import unittest
import httpx

from app.controllers.core_controllers import CoreController
from app.core.config import load_settings
from app.core.dependencies import get_controller
from app.core.security import hash_password
from app.integrations.google.token_verifier import HttpGoogleTokenVerifier
from app.main import app
from app.repositories.interfaces import IAdminRepository
from app.services.core_services import (
    AuthService,
    CategoryService,
    ContentService,
    TemplateService,
)
from app.services.ports.google_auth import (
    GoogleAuthNotConfiguredError,
    GoogleAuthUnavailableError,
    GoogleTokenInvalidError,
    GoogleUserInfo,
)


class FakeAdminRepo(IAdminRepository):
    def __init__(self, admins: list[dict]):
        self.admins = admins

    async def get_by_email(self, email: str) -> dict | None:
        return next((a for a in self.admins if a["email"] == email), None)

    async def get_by_id(self, admin_id: int) -> dict | None:
        return next((a for a in self.admins if a["admin_id"] == admin_id), None)


class FakeGoogleVerifier:
    def __init__(self, result: GoogleUserInfo | Exception):
        self.result = result

    async def verify_id_token(self, id_token: str) -> GoogleUserInfo:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class TestGoogleAuthConfigAndVerifier(unittest.IsolatedAsyncioTestCase):
    def test_load_settings_reads_optional_google_client_id(self):
        without_google = load_settings({"BUILDER_BASE_URL": "http://127.0.0.1:8001"})
        self.assertIsNone(without_google.google_client_id)

        with_google = load_settings(
            {
                "BUILDER_BASE_URL": "http://127.0.0.1:8001",
                "GOOGLE_CLIENT_ID": "  12345.apps.googleusercontent.com  ",
            }
        )
        self.assertEqual(with_google.google_client_id, "12345.apps.googleusercontent.com")

    async def test_verifier_accepts_valid_tokeninfo(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.params.get("id_token"), "valid-token")
            return httpx.Response(
                200,
                json={
                    "aud": "client-123",
                    "iss": "https://accounts.google.com",
                    "email": "Admin@CMS.com",
                    "email_verified": "true",
                    "sub": "google-sub-1",
                    "name": "Admin Demo",
                },
            )

        verifier = HttpGoogleTokenVerifier(
            client_id="client-123",
            transport=httpx.MockTransport(handler),
        )
        try:
            info = await verifier.verify_id_token("valid-token")
            self.assertEqual(info.email, "admin@cms.com")
            self.assertTrue(info.email_verified)
            self.assertEqual(info.sub, "google-sub-1")
        finally:
            await verifier.close()

    async def test_verifier_rejects_missing_client_id(self):
        verifier = HttpGoogleTokenVerifier(client_id=None)
        try:
            with self.assertRaises(GoogleAuthNotConfiguredError):
                await verifier.verify_id_token("any-token")
        finally:
            await verifier.close()

    async def test_verifier_rejects_wrong_audience_and_unverified_email(self):
        def wrong_aud(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "aud": "other-client",
                    "iss": "accounts.google.com",
                    "email": "admin@cms.com",
                    "email_verified": True,
                    "sub": "sub-1",
                },
            )

        verifier = HttpGoogleTokenVerifier(
            client_id="client-123",
            transport=httpx.MockTransport(wrong_aud),
        )
        try:
            with self.assertRaises(GoogleTokenInvalidError):
                await verifier.verify_id_token("token")
        finally:
            await verifier.close()

        def unverified(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "aud": "client-123",
                    "iss": "accounts.google.com",
                    "email": "admin@cms.com",
                    "email_verified": "false",
                    "sub": "sub-1",
                },
            )

        verifier2 = HttpGoogleTokenVerifier(
            client_id="client-123",
            transport=httpx.MockTransport(unverified),
        )
        try:
            with self.assertRaises(GoogleTokenInvalidError):
                await verifier2.verify_id_token("token")
        finally:
            await verifier2.close()

    async def test_verifier_maps_400_to_invalid_and_500_to_unavailable(self):
        verifier_400 = HttpGoogleTokenVerifier(
            client_id="client-123",
            transport=httpx.MockTransport(lambda _: httpx.Response(400, json={"error": "invalid"})),
        )
        try:
            with self.assertRaises(GoogleTokenInvalidError):
                await verifier_400.verify_id_token("bad")
        finally:
            await verifier_400.close()

        verifier_500 = HttpGoogleTokenVerifier(
            client_id="client-123",
            transport=httpx.MockTransport(lambda _: httpx.Response(500)),
        )
        try:
            with self.assertRaises(GoogleAuthUnavailableError):
                await verifier_500.verify_id_token("any")
        finally:
            await verifier_500.close()


class TestGoogleAuthEndpoint(unittest.IsolatedAsyncioTestCase):
    def _build_controller(self, verifier, admin_status="ACTIVE"):
        now = datetime(2026, 10, 13, 10, 0, 0, tzinfo=timezone.utc)
        admin_repo = FakeAdminRepo(
            [
                {
                    "admin_id": 1,
                    "name": "Javi Zárate",
                    "email": "javivi@gmail.com",
                    "password_hash": hash_password("admin12345"),
                    "status": admin_status,
                    "created_at": now,
                }
            ]
        )
        auth_service = AuthService(admin_repo, google_verifier=verifier)
        dummy = object()
        return CoreController(
            auth_service=auth_service,
            category_service=dummy,  # type: ignore[arg-type]
            template_service=dummy,  # type: ignore[arg-type]
            content_service=dummy,  # type: ignore[arg-type]
        )

    async def _post_google(self, controller: CoreController, payload: dict):
        app.dependency_overrides[get_controller] = lambda: controller
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                return await client.post("/api/v1/auth/google", json=payload)
        finally:
            app.dependency_overrides.clear()

    async def test_google_login_success_and_password_login_still_works(self):
        ctrl = self._build_controller(
            FakeGoogleVerifier(
                GoogleUserInfo(email="javivi@gmail.com", email_verified=True, sub="g-1")
            )
        )
        resp = await self._post_google(ctrl, {"id_token": "google-jwt"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("access_token", body)
        self.assertIn("refresh_token", body)
        self.assertEqual(body["token_type"], "Bearer")
        self.assertEqual(body["admin"]["email"], "javivi@gmail.com")

        # El login tradicional sigue funcionando igual
        app.dependency_overrides[get_controller] = lambda: ctrl
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                resp_pw = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "javivi@gmail.com", "password": "admin12345"},
                )
            self.assertEqual(resp_pw.status_code, 200)
        finally:
            app.dependency_overrides.clear()

    async def test_google_login_rejects_unauthorized_email(self):
        ctrl = self._build_controller(
            FakeGoogleVerifier(
                GoogleUserInfo(email="intruso@gmail.com", email_verified=True, sub="g-2")
            )
        )
        resp = await self._post_google(ctrl, {"id_token": "google-jwt"})
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["error"]["code"], "UNAUTHORIZED")

    async def test_google_login_rejects_inactive_admin(self):
        ctrl = self._build_controller(
            FakeGoogleVerifier(
                GoogleUserInfo(email="javivi@gmail.com", email_verified=True, sub="g-1")
            ),
            admin_status="INACTIVE",
        )
        resp = await self._post_google(ctrl, {"id_token": "google-jwt"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["error"]["code"], "ACCOUNT_DISABLED")

    async def test_google_login_maps_error_states(self):
        resp_invalid = await self._post_google(
            self._build_controller(FakeGoogleVerifier(GoogleTokenInvalidError())),
            {"id_token": "bad"},
        )
        self.assertEqual(resp_invalid.status_code, 401)

        resp_not_cfg = await self._post_google(
            self._build_controller(None),
            {"id_token": "any"},
        )
        self.assertEqual(resp_not_cfg.status_code, 503)
        self.assertEqual(resp_not_cfg.json()["error"]["code"], "GOOGLE_AUTH_NOT_CONFIGURED")

        resp_unavail = await self._post_google(
            self._build_controller(FakeGoogleVerifier(GoogleAuthUnavailableError())),
            {"id_token": "any"},
        )
        self.assertEqual(resp_unavail.status_code, 502)
        self.assertEqual(resp_unavail.json()["error"]["code"], "BAD_GATEWAY")
