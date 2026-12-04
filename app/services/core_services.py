import copy
from datetime import datetime, timezone
import logging
from pydantic import TypeAdapter, ValidationError

from app.core.config import DEFAULT_TEMPLATE_CONFIG
from app.core.exceptions import AppError
from app.core.security import verify_password, create_tokens
from app.integrations.builder.snapshot import (
    build_preview_snapshot,
    build_publication_snapshot,
    extract_template_config_from_css,
    inject_theme_css,
    split_theme_and_content_blocks,
)
from app.repositories.interfaces import (
    IAdminRepository,
    ICategoryRepository,
    IDraftRepository,
    IPublicationRepository,
    ITemplateRepository,
    ITransactionManager,
)
from app.schemas.models import ContentBlock, RESERVED_SLUGS
from app.services.ports.google_auth import (
    GoogleAuthNotConfiguredError,
    GoogleAuthUnavailableError,
    GoogleTokenInvalidError,
    GoogleTokenVerifier,
)
from app.services.ports.site_builder import (
    BuilderRejectedError,
    BuilderUnavailableError,
    SiteBuilder,
)

logger = logging.getLogger(__name__)
_PUBLISH_BLOCKS_ADAPTER = TypeAdapter(list[ContentBlock])


class AuthService:
    def __init__(
        self,
        admin_repo: IAdminRepository,
        google_verifier: GoogleTokenVerifier | None = None,
    ):
        self.admin_repo = admin_repo
        self.google_verifier = google_verifier

    def _issue_admin_session(self, admin: dict) -> dict:
        if admin["status"] == "INACTIVE":
            raise AppError(403, "ACCOUNT_DISABLED", "La cuenta de administrador está inactiva")
        tokens = create_tokens(admin["admin_id"], admin["email"])
        return {**tokens, "admin": admin}

    async def login(self, email: str, password: str) -> dict:
        admin = await self.admin_repo.get_by_email(email)
        if not admin or not verify_password(password, admin["password_hash"]):
            raise AppError(401, "UNAUTHORIZED", "Credenciales inválidas")
        return self._issue_admin_session(admin)

    async def login_with_google(self, id_token: str) -> dict:
        if self.google_verifier is None:
            raise AppError(
                503,
                "GOOGLE_AUTH_NOT_CONFIGURED",
                "El inicio de sesión con Google no está configurado en el servidor",
            )
        try:
            user_info = await self.google_verifier.verify_id_token(id_token)
        except GoogleAuthNotConfiguredError as exc:
            raise AppError(
                503,
                "GOOGLE_AUTH_NOT_CONFIGURED",
                "El inicio de sesión con Google no está configurado en el servidor",
            ) from exc
        except GoogleTokenInvalidError as exc:
            raise AppError(401, "UNAUTHORIZED", "Token de Google inválido o expirado") from exc
        except GoogleAuthUnavailableError as exc:
            raise AppError(
                502,
                "BAD_GATEWAY",
                "No se pudo verificar el token con Google. Inténtalo de nuevo.",
            ) from exc

        admin = await self.admin_repo.get_by_email(user_info.email)
        if not admin:
            raise AppError(
                401,
                "UNAUTHORIZED",
                "La cuenta de Google no está autorizada como administrador",
            )
        return self._issue_admin_session(admin)


class CategoryService:
    def __init__(
        self,
        category_repo: ICategoryRepository,
        draft_repo: IDraftRepository,
        pub_repo: IPublicationRepository,
    ):
        self.category_repo = category_repo
        self.draft_repo = draft_repo
        self.pub_repo = pub_repo

    async def list_categories(self) -> list[dict]:
        return await self.category_repo.get_all()

    async def create_category(self, data: dict) -> dict:
        if await self.category_repo.get_by_slug(data["slug"]):
            raise AppError(409, "CONFLICT", f"El slug '{data['slug']}' ya existe en categorías")
        return await self.category_repo.create(data)

    async def delete_category(self, category_id: int) -> None:
        if not await self.category_repo.get_by_id(category_id):
            raise AppError(404, "NOT_FOUND", "Categoría no encontrada")
        # Regla 7: No eliminar si está en uso
        in_drafts = any(d["category_id"] == category_id for d in await self.draft_repo.get_all())
        in_pubs = any(p["category_id"] == category_id for p in await self.pub_repo.get_all())
        if in_drafts or in_pubs:
            raise AppError(409, "CONFLICT", "No se puede eliminar una categoría en uso")
        await self.category_repo.delete(category_id)


class TemplateService:
    def __init__(
        self,
        template_repo: ITemplateRepository,
        draft_repo: IDraftRepository,
        pub_repo: IPublicationRepository,
    ):
        self.template_repo = template_repo
        self.draft_repo = draft_repo
        self.pub_repo = pub_repo

    async def list_templates(self) -> list[dict]:
        return await self.template_repo.get_all()

    async def create_template(self, data: dict) -> dict:
        return await self.template_repo.create(data)

    async def delete_template(self, template_id: int) -> None:
        if not await self.template_repo.get_by_id(template_id):
            raise AppError(404, "NOT_FOUND", "Plantilla no encontrada")
        # Regla 7: No eliminar si está en uso
        in_drafts = any(d["template_id"] == template_id for d in await self.draft_repo.get_all())
        in_pubs = any(p["template_id"] == template_id for p in await self.pub_repo.get_all())
        if in_drafts or in_pubs:
            raise AppError(409, "CONFLICT", "No se puede eliminar una plantilla en uso")
        await self.template_repo.delete(template_id)


class ContentService:
    def __init__(
        self,
        draft_repo: IDraftRepository,
        pub_repo: IPublicationRepository,
        category_repo: ICategoryRepository,
        template_repo: ITemplateRepository,
        admin_repo: IAdminRepository,
        site_builder: SiteBuilder,
        tx_manager: ITransactionManager,
    ):
        self.draft_repo = draft_repo
        self.pub_repo = pub_repo
        self.category_repo = category_repo
        self.template_repo = template_repo
        self.admin_repo = admin_repo
        self.site_builder = site_builder
        self.tx_manager = tx_manager

    async def _ensure_unique_slug(self, slug: str, exclude_draft_id: int | None = None) -> None:
        # Regla 1: El slug es único entre todos los borradores y publicaciones
        existing_draft = await self.draft_repo.get_by_slug(slug)
        if existing_draft and existing_draft["draft_id"] != exclude_draft_id:
            raise AppError(409, "CONFLICT", f"El slug '{slug}' ya está en uso por otro borrador")
        if await self.pub_repo.get_by_slug(slug):
            raise AppError(409, "CONFLICT", f"El slug '{slug}' ya está en uso por una publicación")

    async def _compensate_delete(self, slug: str) -> None:
        try:
            await self.site_builder.delete_page(slug)
        except Exception as exc:
            logger.error(
                "Compensación delete_page falló para slug='%s' (%s). estado inconsistente: ejecutar resincronización",
                slug,
                exc.__class__.__name__,
            )

    async def _compensate_publish(self, snapshot: dict | None, slug: str) -> None:
        if not snapshot:
            logger.error(
                "No se pudo compensar publish_page para slug='%s' por falta de snapshot. estado inconsistente: ejecutar resincronización",
                slug,
            )
            return
        try:
            await self.site_builder.publish_page(snapshot)
        except Exception as exc:
            logger.error(
                "Compensación publish_page falló para slug='%s' (%s). estado inconsistente: ejecutar resincronización",
                slug,
                exc.__class__.__name__,
            )

    async def create_draft(self, data: dict) -> dict:
        await self._ensure_unique_slug(data["slug"])
        if not await self.category_repo.get_by_id(data["category_id"]):
            raise AppError(400, "VALIDATION_ERROR", "La categoría especificada no existe")
        if not await self.template_repo.get_by_id(data["template_id"]):
            raise AppError(400, "VALIDATION_ERROR", "La plantilla especificada no existe")
        return await self.draft_repo.create(data)

    async def list_drafts(self, category_id: int | None = None) -> list[dict]:
        return await self.draft_repo.get_all(category_id=category_id)

    async def get_draft(self, draft_id: int) -> dict:
        draft = await self.draft_repo.get_by_id(draft_id)
        if not draft:
            raise AppError(404, "NOT_FOUND", "Borrador no encontrado")
        return draft

    async def update_draft(self, draft_id: int, data: dict) -> dict:
        await self.get_draft(draft_id)
        await self._ensure_unique_slug(data["slug"], exclude_draft_id=draft_id)
        return await self.draft_repo.update(draft_id, data)

    async def delete_draft(self, draft_id: int) -> None:
        await self.get_draft(draft_id)
        await self.draft_repo.delete(draft_id)

    async def preview_draft_html(self, draft_id: int, admin_id: int | None = None) -> str:
        """Renderiza la vista previa HTML del borrador a través de builder-sites sin escribir en BD."""
        draft = await self.get_draft(draft_id)
        theme_block, content_only = split_theme_and_content_blocks(draft.get("content_blocks") or [])
        if len(content_only) < 1:
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "El borrador debe tener al menos un bloque de contenido para previsualizar",
                [{"field": "content_blocks", "issue": "min_items_1"}],
            )

        category = await self.category_repo.get_by_id(draft["category_id"])
        if not category:
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "La categoría del borrador no existe",
                [{"field": "category_id", "issue": "not_found"}],
            )
        template = await self.template_repo.get_by_id(draft["template_id"])
        template_config = (
            (template.get("config") if template else None)
            or extract_template_config_from_css(template.get("css") if template else None)
            or DEFAULT_TEMPLATE_CONFIG
        )
        admin = await self.admin_repo.get_by_id(admin_id) if admin_id is not None else None
        author_name = admin["name"] if admin else None

        snapshot = build_preview_snapshot(draft, category, template_config, author_name)
        html = await self.site_builder.render_preview(snapshot)
        return inject_theme_css(html, theme_block)

    async def publish_draft(self, draft_id: int, admin_id: int | None = None) -> dict:
        """Publica un borrador dentro de una transacción BD llamando a builder-sites antes del COMMIT."""
        should_compensate_delete = False
        slug_to_compensate: str | None = None

        try:
            async with self.tx_manager.transaction():
                draft = await self.draft_repo.get_by_id_for_update(draft_id)
                if not draft:
                    raise AppError(404, "NOT_FOUND", "Borrador no encontrado")

                details: list[dict] = []
                if len(draft["title"]) > 70:
                    details.append({"field": "title", "issue": "max_length_70"})
                if len(draft["meta_description"]) > 160:
                    details.append({"field": "meta_description", "issue": "max_length_160"})
                if draft["slug"] in RESERVED_SLUGS:
                    details.append({"field": "slug", "issue": "reserved"})

                category = await self.category_repo.get_by_id(draft["category_id"])
                if not category:
                    details.append({"field": "category_id", "issue": "not_found"})

                template = await self.template_repo.get_by_id(draft["template_id"])
                if not template:
                    details.append({"field": "template_id", "issue": "not_found"})

                blocks = draft.get("content_blocks") or []
                theme_indices = [i for i, b in enumerate(blocks) if b.get("type") == "theme"]
                if len(theme_indices) > 1 or (theme_indices and theme_indices[0] != 0):
                    details.append({"field": "content_blocks", "issue": "invalid_position"})

                _, content_only = split_theme_and_content_blocks(blocks)
                if len(content_only) < 1:
                    details.append({"field": "content_blocks", "issue": "min_items_1"})
                else:
                    try:
                        _PUBLISH_BLOCKS_ADAPTER.validate_python(blocks)
                    except ValidationError as exc:
                        for err in exc.errors():
                            loc_str = ".".join(str(part) for part in err["loc"])
                            field = f"content_blocks.{loc_str}" if loc_str else "content_blocks"
                            issue = err["type"] if err["type"] in ("invalid_format", "reserved", "invalid_position") else "invalid_format"
                            details.append({"field": field, "issue": issue})

                if details:
                    raise AppError(
                        400,
                        "VALIDATION_ERROR",
                        "El borrador no cumple los requisitos para publicarse",
                        details,
                    )

                if await self.pub_repo.get_by_slug(draft["slug"]):
                    raise AppError(
                        409,
                        "CONFLICT",
                        f"El slug '{draft['slug']}' ya está en uso por una publicación",
                    )

                frozen_template = copy.deepcopy(template.get("config") or DEFAULT_TEMPLATE_CONFIG)
                admin = await self.admin_repo.get_by_id(admin_id) if admin_id is not None else None
                author_name = admin["name"] if admin else None

                now = datetime.now(timezone.utc)
                pub_data = {
                    "title": draft["title"],
                    "slug": draft["slug"],
                    "meta_description": draft["meta_description"],
                    "category_id": draft["category_id"],
                    "template_id": draft["template_id"],
                    "content_blocks": draft["content_blocks"],
                    "status": "PUBLISHED",
                    "public_url": f"/{draft['slug']}/",
                    "published_at": now,
                    "archived_at": None,
                    "frozen_template": frozen_template,
                    "published_by_name": author_name,
                }
                slug_to_compensate = draft["slug"]
                publication = await self.pub_repo.create(pub_data)
                await self.draft_repo.delete(draft_id)

                snapshot = build_publication_snapshot(publication, category, author_name)
                should_compensate_delete = True
                built = await self.site_builder.publish_page(snapshot)
                publication = await self.pub_repo.update_public_url(
                    publication["publication_id"], built.public_url
                )
            return publication
        except (AppError, BuilderUnavailableError, BuilderRejectedError):
            if should_compensate_delete and slug_to_compensate:
                await self._compensate_delete(slug_to_compensate)
            raise
        except Exception as exc:
            logger.error("Error inesperado al publicar draft_id=%s: %s", draft_id, exc.__class__.__name__)
            if should_compensate_delete and slug_to_compensate:
                await self._compensate_delete(slug_to_compensate)
            raise AppError(500, "INTERNAL_ERROR", "Error interno al completar la publicación") from exc

    async def list_publications(self, status: str | None = None, category_id: int | None = None) -> list[dict]:
        return await self.pub_repo.get_all(status=status, category_id=category_id)

    async def get_publication(self, publication_id: int) -> dict:
        pub = await self.pub_repo.get_by_id(publication_id)
        if not pub:
            raise AppError(404, "NOT_FOUND", "Publicación no encontrada")
        return pub

    async def change_publication_status(self, publication_id: int, new_status: str) -> dict:
        """Archiva o restaura una publicación coordinando BD y builder-sites con compensación."""
        compensation_kind: str | None = None
        compensation_slug: str | None = None
        rollback_snapshot: dict | None = None

        try:
            async with self.tx_manager.transaction():
                pub = await self.pub_repo.get_by_id_for_update(publication_id)
                if not pub:
                    raise AppError(404, "NOT_FOUND", "Publicación no encontrada")
                if pub["status"] == new_status:
                    raise AppError(
                        409,
                        "CONFLICT",
                        f"La publicación ya se encuentra en estado {new_status}",
                    )

                category = await self.category_repo.get_by_id(pub["category_id"])
                compensation_slug = pub["slug"]

                if new_status == "ARCHIVED":
                    if category:
                        rollback_snapshot = build_publication_snapshot(
                            pub, category, pub.get("published_by_name")
                        )
                    updated = await self.pub_repo.update_status(
                        publication_id, "ARCHIVED", datetime.now(timezone.utc)
                    )
                    compensation_kind = "publish"
                    await self.site_builder.delete_page(pub["slug"])
                else:
                    if not category:
                        raise AppError(
                            400,
                            "VALIDATION_ERROR",
                            "La categoría de la publicación no existe",
                            [{"field": "category_id", "issue": "not_found"}],
                        )
                    updated = await self.pub_repo.update_status(publication_id, "PUBLISHED", None)
                    snapshot = build_publication_snapshot(
                        updated, category, updated.get("published_by_name")
                    )
                    compensation_kind = "delete"
                    built = await self.site_builder.publish_page(snapshot)
                    updated = await self.pub_repo.update_public_url(
                        publication_id, built.public_url
                    )
            return updated
        except (AppError, BuilderUnavailableError, BuilderRejectedError):
            if compensation_kind == "delete" and compensation_slug:
                await self._compensate_delete(compensation_slug)
            elif compensation_kind == "publish" and compensation_slug:
                await self._compensate_publish(rollback_snapshot, compensation_slug)
            raise
        except Exception as exc:
            logger.error(
                "Error inesperado al cambiar estado de publication_id=%s: %s",
                publication_id,
                exc.__class__.__name__,
            )
            if compensation_kind == "delete" and compensation_slug:
                await self._compensate_delete(compensation_slug)
            elif compensation_kind == "publish" and compensation_slug:
                await self._compensate_publish(rollback_snapshot, compensation_slug)
            raise AppError(
                500, "INTERNAL_ERROR", "Error interno al actualizar el estado de la publicación"
            ) from exc

    async def get_public_publications(self, category_slug: str | None = None) -> list[dict]:
        category_id = None
        if category_slug:
            cat = await self.category_repo.get_by_slug(category_slug)
            if not cat:
                return []
            category_id = cat["category_id"]
        return await self.pub_repo.get_all(status="PUBLISHED", category_id=category_id)

    async def get_public_publication_by_slug(self, slug: str) -> dict:
        pub = await self.pub_repo.get_by_slug(slug)
        if not pub or pub["status"] != "PUBLISHED":
            raise AppError(404, "NOT_FOUND", "Publicación no encontrada")
        return pub
