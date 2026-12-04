from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class GoogleUserInfo:
    email: str
    email_verified: bool
    sub: str
    name: str | None = None


class GoogleAuthNotConfiguredError(Exception):
    """Falta configurar GOOGLE_CLIENT_ID en el servidor."""


class GoogleTokenInvalidError(Exception):
    """El id_token de Google es inválido, expiró o no pertenece a esta app."""


class GoogleAuthUnavailableError(Exception):
    """No fue posible comunicarse con Google para verificar el token."""


class GoogleTokenVerifier(Protocol):
    async def verify_id_token(self, id_token: str) -> GoogleUserInfo: ...
