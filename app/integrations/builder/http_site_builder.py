import logging
import time
import httpx

from app.services.ports.site_builder import (
    BuilderNotFoundError,
    BuilderRejectedError,
    BuilderUnavailableError,
    BuiltLanding,
    BuiltPage,
    UploadedLandingAsset,
)

logger = logging.getLogger(__name__)


class HttpSiteBuilder:
    """Adaptador HTTP para consumir builder-sites usando un cliente httpx reutilizable."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ):
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds, connect=3.0),
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        start = time.perf_counter()
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "Builder HTTP %s %s -> TIMEOUT (%.1f ms): %s",
                method,
                path,
                elapsed_ms,
                exc.__class__.__name__,
            )
            raise BuilderUnavailableError("Tiempo de espera agotado al contactar el Builder") from exc
        except httpx.TransportError as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "Builder HTTP %s %s -> TRANSPORT_ERROR (%.1f ms): %s",
                method,
                path,
                elapsed_ms,
                exc.__class__.__name__,
            )
            raise BuilderUnavailableError("No se pudo conectar con el Builder") from exc

        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "Builder HTTP %s %s -> %d (%.1f ms)",
            method,
            path,
            response.status_code,
            elapsed_ms,
        )
        return response

    def _handle_validation_error(self, response: httpx.Response, method: str, path: str) -> None:
        try:
            payload = response.json()
        except ValueError as exc:
            logger.error(
                "Builder HTTP %s %s devolvió 400 con JSON inválido",
                method,
                path,
            )
            raise BuilderUnavailableError("Respuesta 400 inválida del Builder") from exc

        error_obj = payload.get("error") if isinstance(payload, dict) else None
        if not isinstance(error_obj, dict) or error_obj.get("code") != "VALIDATION_ERROR":
            logger.error(
                "Builder HTTP %s %s devolvió 400 con formato inesperado: code=%s",
                method,
                path,
                error_obj.get("code") if isinstance(error_obj, dict) else None,
            )
            raise BuilderUnavailableError("Respuesta 400 inesperada del Builder")

        message = str(error_obj.get("message") or "Datos inválidos para el generador del sitio")
        details = error_obj.get("details")
        if not isinstance(details, list):
            details = []
        raise BuilderRejectedError(message=message, details=details)

    async def publish_page(self, snapshot: dict) -> BuiltPage:
        slug = snapshot["slug"]
        path = f"/api/v1/pages/{slug}"
        response = await self._request("PUT", path, json=snapshot)

        if response.status_code in (200, 201):
            try:
                data = response.json()
                return BuiltPage(
                    slug=str(data["slug"]),
                    public_url=str(data["public_url"]),
                    checksum_sha256=str(data["checksum_sha256"]),
                    created=bool(data["created"]),
                )
            except (ValueError, KeyError, TypeError) as exc:
                logger.error(
                    "Builder HTTP PUT %s devolvió %d con cuerpo ilegible",
                    path,
                    response.status_code,
                )
                raise BuilderUnavailableError("Respuesta inválida del Builder al publicar") from exc

        if response.status_code == 400:
            self._handle_validation_error(response, "PUT", path)

        logger.error("Builder HTTP PUT %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def delete_page(self, slug: str) -> None:
        path = f"/api/v1/pages/{slug}"
        response = await self._request("DELETE", path)

        if response.status_code in (204, 404):
            return

        if response.status_code == 400:
            self._handle_validation_error(response, "DELETE", path)

        logger.error("Builder HTTP DELETE %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def render_preview(self, snapshot: dict) -> str:
        path = "/api/v1/render"
        response = await self._request("POST", path, json=snapshot)

        if response.status_code == 200:
            return response.text

        if response.status_code == 400:
            self._handle_validation_error(response, "POST", path)

        logger.error("Builder HTTP POST %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def publish_landing(self, snapshot: dict) -> BuiltLanding:
        path = "/api/v1/landing"
        response = await self._request("PUT", path, json=snapshot)

        if response.status_code in (200, 201):
            try:
                data = response.json()
                return BuiltLanding(
                    public_url=str(data["public_url"]),
                    checksum_sha256=str(data["checksum_sha256"]),
                    created=bool(data["created"]),
                )
            except (ValueError, KeyError, TypeError) as exc:
                logger.error(
                    "Builder HTTP PUT %s devolvió %d con cuerpo ilegible",
                    path,
                    response.status_code,
                )
                raise BuilderUnavailableError("Respuesta inválida del Builder al publicar landing") from exc

        if response.status_code == 400:
            self._handle_validation_error(response, "PUT", path)

        logger.error("Builder HTTP PUT %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def render_landing_preview(
        self, snapshot: dict, asset_base_url: str | None = None
    ) -> str:
        path = "/api/v1/landing/render"
        params = {"asset_base_url": asset_base_url} if asset_base_url else None
        response = await self._request("POST", path, json=snapshot, params=params)

        if response.status_code == 200:
            return response.text

        if response.status_code == 400:
            self._handle_validation_error(response, "POST", path)

        logger.error("Builder HTTP POST %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def upload_landing_asset(
        self, filename: str, content: bytes, content_type: str
    ) -> UploadedLandingAsset:
        path = "/api/v1/landing/assets"
        files = {"file": (filename, content, content_type)}
        response = await self._request("POST", path, files=files)

        if response.status_code in (200, 201):
            try:
                data = response.json()
                return UploadedLandingAsset(
                    filename=str(data["filename"]),
                    relative_url=str(data["relative_url"]),
                    public_url=str(data["public_url"]),
                    content_type=str(data["content_type"]),
                    size_bytes=int(data["size_bytes"]),
                )
            except (ValueError, KeyError, TypeError) as exc:
                logger.error(
                    "Builder HTTP POST %s devolvió %d con cuerpo ilegible",
                    path,
                    response.status_code,
                )
                raise BuilderUnavailableError("Respuesta inválida del Builder al subir asset") from exc

        if response.status_code == 400:
            self._handle_validation_error(response, "POST", path)

        if response.status_code == 413:
            raise BuilderRejectedError(
                message="La imagen excede el tamaño máximo permitido (5 MB)",
                details=[{"field": "file", "issue": "max_size_exceeded"}],
            )

        logger.error("Builder HTTP POST %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def get_landing_asset(self, filename: str) -> tuple[bytes, str]:
        path = f"/api/v1/landing/assets/{filename}"
        response = await self._request("GET", path)

        if response.status_code == 200:
            content_type = response.headers.get("content-type", "application/octet-stream")
            return response.content, content_type

        if response.status_code == 404:
            raise BuilderNotFoundError("Asset de landing no encontrado")

        if response.status_code == 400:
            self._handle_validation_error(response, "GET", path)

        logger.error("Builder HTTP GET %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")

    async def delete_landing_asset(self, filename: str) -> None:
        path = f"/api/v1/landing/assets/{filename}"
        response = await self._request("DELETE", path)

        if response.status_code in (204, 404):
            return

        if response.status_code == 400:
            self._handle_validation_error(response, "DELETE", path)

        logger.error("Builder HTTP DELETE %s devolvió estado inesperado %d", path, response.status_code)
        raise BuilderUnavailableError(f"Error inesperado del Builder (HTTP {response.status_code})")
