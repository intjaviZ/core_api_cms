import httpx

from app.services.ports.google_auth import (
    GoogleAuthNotConfiguredError,
    GoogleAuthUnavailableError,
    GoogleTokenInvalidError,
    GoogleTokenVerifier,
    GoogleUserInfo,
)

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
VALID_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


class HttpGoogleTokenVerifier(GoogleTokenVerifier):
    """Verifica id_token de Google Identity Services contra el endpoint tokeninfo."""

    def __init__(
        self,
        client_id: str | None,
        timeout_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._client_id = (client_id or "").strip() or None
        self._client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)

    async def verify_id_token(self, id_token: str) -> GoogleUserInfo:
        if not self._client_id:
            raise GoogleAuthNotConfiguredError("GOOGLE_CLIENT_ID no está configurado")

        try:
            response = await self._client.get(
                GOOGLE_TOKENINFO_URL,
                params={"id_token": id_token},
            )
        except httpx.HTTPError as exc:
            raise GoogleAuthUnavailableError(
                "Error de red al verificar el token con Google"
            ) from exc

        if response.status_code in (400, 401):
            raise GoogleTokenInvalidError("Token de Google inválido o expirado")
        if response.status_code != 200:
            raise GoogleAuthUnavailableError(
                f"Google respondió con estado inesperado: {response.status_code}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise GoogleAuthUnavailableError("Respuesta inválida de Google") from exc

        if payload.get("aud") != self._client_id:
            raise GoogleTokenInvalidError("El token no pertenece a este GOOGLE_CLIENT_ID")

        if payload.get("iss") not in VALID_ISSUERS:
            raise GoogleTokenInvalidError("Emisor del token inválido")

        email_verified = payload.get("email_verified") in (True, "true", "True")
        email = (payload.get("email") or "").strip().lower()
        sub = (payload.get("sub") or "").strip()

        if not email_verified or not email or not sub:
            raise GoogleTokenInvalidError("La cuenta de Google no tiene correo verificado")

        return GoogleUserInfo(
            email=email,
            email_verified=True,
            sub=sub,
            name=payload.get("name"),
        )

    async def close(self) -> None:
        await self._client.aclose()
