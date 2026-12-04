from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class BuiltPage:
    slug: str
    public_url: str
    checksum_sha256: str
    created: bool


@dataclass(frozen=True)
class BuiltLanding:
    public_url: str
    checksum_sha256: str
    created: bool


@dataclass(frozen=True)
class UploadedLandingAsset:
    filename: str
    relative_url: str
    public_url: str
    content_type: str
    size_bytes: int


class BuilderUnavailableError(Exception):
    """El servicio builder-sites no respondió a tiempo, falló o devolvió una respuesta inesperada."""

    def __init__(self, message: str = "El generador del sitio no está disponible"):
        super().__init__(message)
        self.message = message


class BuilderRejectedError(Exception):
    """El servicio builder-sites rechazó el snapshot o archivo con 400 VALIDATION_ERROR."""

    def __init__(self, message: str, details: list[dict] | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or []


class BuilderNotFoundError(Exception):
    """El recurso solicitado en builder-sites no existe (404)."""

    def __init__(self, message: str = "Recurso no encontrado en el generador del sitio"):
        super().__init__(message)
        self.message = message


class SiteBuilder(Protocol):
    async def publish_page(self, snapshot: dict) -> BuiltPage: ...

    async def delete_page(self, slug: str) -> None: ...

    async def render_preview(self, snapshot: dict) -> str: ...

    async def publish_landing(self, snapshot: dict) -> BuiltLanding: ...

    async def render_landing_preview(
        self, snapshot: dict, asset_base_url: str | None = None
    ) -> str: ...

    async def upload_landing_asset(
        self, filename: str, content: bytes, content_type: str
    ) -> UploadedLandingAsset: ...

    async def get_landing_asset(self, filename: str) -> tuple[bytes, str]: ...

    async def delete_landing_asset(self, filename: str) -> None: ...
