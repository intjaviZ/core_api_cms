from datetime import datetime, timezone

from app.core.exceptions import AppError
from app.integrations.builder.snapshot import build_landing_snapshot
from app.repositories.interfaces import ILandingRepository, ITransactionManager
from app.schemas.landing import (
    ALLOWED_LANDING_ASSET_MIME_TYPES,
    DEFAULT_HERO_NAME,
    DEFAULT_PRIMARY_CTA,
    DEFAULT_SECONDARY_CTA,
    MAX_LANDING_ASSET_BYTES,
    HeroCta,
    HeroSegment,
    LandingAssetOut,
    LandingExperienceIn,
    LandingExperienceOut,
    LandingFullOut,
    LandingPresentationIn,
    LandingPresentationOut,
    LandingProfileOut,
    LandingProfileUpdateIn,
    LandingPublishOut,
    LandingReorderIn,
    LandingToolIn,
    LandingToolOut,
    build_landing_preview_url,
    is_valid_landing_asset_filename,
)
from app.services.ports.site_builder import SiteBuilder


class LandingService:
    """Orquesta la gestión de la Landing Page, sus assets, vista previa y publicación."""

    def __init__(
        self,
        landing_repo: ILandingRepository,
        site_builder: SiteBuilder,
        tx_manager: ITransactionManager,
    ):
        self.landing_repo = landing_repo
        self.site_builder = site_builder
        self.tx_manager = tx_manager

    @staticmethod
    def _to_profile_out(
        row: dict, public_base_url: str | None = None
    ) -> LandingProfileOut:
        segments = [
            HeroSegment(text=seg["text"], accent=bool(seg.get("accent", False)))
            for seg in (row.get("hero_segments") or [])
        ]
        hero_name = (
            row["hero_name"]
            if row.get("hero_name") is not None
            else DEFAULT_HERO_NAME
        )
        avatar_image_url = row.get("avatar_image_url") or None
        avatar_preview_url = (
            build_landing_preview_url(avatar_image_url, public_base_url=public_base_url)
            if avatar_image_url
            else None
        )
        primary_cta = HeroCta(**(row.get("hero_primary_cta") or DEFAULT_PRIMARY_CTA))
        secondary_cta = HeroCta(**(row.get("hero_secondary_cta") or DEFAULT_SECONDARY_CTA))
        return LandingProfileOut(
            hero_name=hero_name,
            h1=row.get("h1") or "",
            avatar_image_url=avatar_image_url,
            avatar_preview_url=avatar_preview_url,
            meta_description=row.get("meta_description") or "",
            hero_segments=segments,
            hero_primary_cta=primary_cta,
            hero_secondary_cta=secondary_cta,
            about_paragraphs=list(row.get("about_paragraphs") or []),
            public_url=row.get("public_url"),
            checksum_sha256=row.get("checksum_sha256"),
            published_at=row.get("published_at"),
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _to_tool_out(row: dict, public_base_url: str | None = None) -> LandingToolOut:
        image_url = row["image_url"]
        return LandingToolOut(
            tool_id=row["tool_id"],
            name=row["name"],
            image_url=image_url,
            preview_url=build_landing_preview_url(image_url, public_base_url=public_base_url),
            sort_order=row["sort_order"],
        )

    @staticmethod
    def _to_experience_out(row: dict) -> LandingExperienceOut:
        return LandingExperienceOut(
            experience_id=row["experience_id"],
            title=row["title"],
            project_url=row["project_url"],
            year=row["year"],
            description=row["description"],
            technologies=list(row.get("technologies") or []),
            sort_order=row["sort_order"],
        )

    @staticmethod
    def _to_presentation_out(
        row: dict, public_base_url: str | None = None
    ) -> LandingPresentationOut:
        image_url = row["image_url"]
        return LandingPresentationOut(
            presentation_id=row["presentation_id"],
            name=row["name"],
            event_type=row["event_type"],
            description=row["description"],
            image_url=image_url,
            preview_url=build_landing_preview_url(image_url, public_base_url=public_base_url),
            sort_order=row["sort_order"],
        )

    @staticmethod
    def _validate_profile_ready(profile: dict) -> None:
        details: list[dict[str, str]] = []
        hero_name = (profile.get("hero_name") or "").strip()
        if not hero_name or len(hero_name) > 100:
            details.append({"field": "hero_name", "issue": "required"})

        h1 = (profile.get("h1") or "").strip()
        if not h1 or len(h1) > 140:
            details.append({"field": "h1", "issue": "required"})

        hero_segments = profile.get("hero_segments") or []
        if not isinstance(hero_segments, list) or len(hero_segments) < 1:
            details.append({"field": "hero_segments", "issue": "required"})
        else:
            for idx, seg in enumerate(hero_segments):
                if not isinstance(seg, dict) or not str(seg.get("text") or ""):
                    details.append({"field": f"hero_segments.{idx}.text", "issue": "required"})

        about_paragraphs = profile.get("about_paragraphs") or []
        if not isinstance(about_paragraphs, list) or len(about_paragraphs) < 1:
            details.append({"field": "about_paragraphs", "issue": "required"})
        else:
            for idx, paragraph in enumerate(about_paragraphs):
                if not isinstance(paragraph, str) or not paragraph.strip():
                    details.append({"field": f"about_paragraphs.{idx}", "issue": "required"})

        if details:
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "El perfil de la landing debe estar completo antes de previsualizar o publicar",
                details,
            )

    # --- Full state & Profile ---
    async def get_full_landing(
        self, public_base_url: str | None = None
    ) -> LandingFullOut:
        profile = await self.landing_repo.get_profile()
        tools = await self.landing_repo.list_tools()
        experiences = await self.landing_repo.list_experiences()
        presentations = await self.landing_repo.list_presentations()
        return LandingFullOut(
            profile=self._to_profile_out(profile, public_base_url=public_base_url),
            tools=[self._to_tool_out(t, public_base_url=public_base_url) for t in tools],
            experiences=[self._to_experience_out(e) for e in experiences],
            presentations=[
                self._to_presentation_out(p, public_base_url=public_base_url)
                for p in presentations
            ],
        )

    async def update_profile(
        self,
        payload: LandingProfileUpdateIn,
        admin_id: int,
        public_base_url: str | None = None,
    ) -> LandingProfileOut:
        row = await self.landing_repo.update_profile(
            payload.model_dump(),
            admin_id=admin_id,
        )
        return self._to_profile_out(row, public_base_url=public_base_url)

    # --- Tools ---
    async def create_tool(
        self, payload: LandingToolIn, public_base_url: str | None = None
    ) -> LandingToolOut:
        row = await self.landing_repo.create_tool(payload.model_dump())
        return self._to_tool_out(row, public_base_url=public_base_url)

    async def update_tool(
        self, tool_id: int, payload: LandingToolIn, public_base_url: str | None = None
    ) -> LandingToolOut:
        row = await self.landing_repo.update_tool(tool_id, payload.model_dump())
        if not row:
            raise AppError(404, "NOT_FOUND", "Herramienta no encontrada")
        return self._to_tool_out(row, public_base_url=public_base_url)

    async def delete_tool(self, tool_id: int) -> None:
        deleted = await self.landing_repo.delete_tool(tool_id)
        if not deleted:
            raise AppError(404, "NOT_FOUND", "Herramienta no encontrada")

    async def reorder_tools(
        self, payload: LandingReorderIn, public_base_url: str | None = None
    ) -> list[LandingToolOut]:
        existing = await self.landing_repo.list_tools()
        existing_ids = {item["tool_id"] for item in existing}
        missing = [item_id for item_id in payload.ids if item_id not in existing_ids]
        if missing:
            raise AppError(
                404,
                "NOT_FOUND",
                "Una o más herramientas especificadas no existen",
                [{"field": "ids", "issue": f"not_found:{missing}"}],
            )
        async with self.tx_manager.transaction():
            rows = await self.landing_repo.reorder_tools(payload.ids)
        return [self._to_tool_out(r, public_base_url=public_base_url) for r in rows]

    # --- Experiences ---
    async def create_experience(self, payload: LandingExperienceIn) -> LandingExperienceOut:
        row = await self.landing_repo.create_experience(payload.model_dump())
        return self._to_experience_out(row)

    async def update_experience(
        self, experience_id: int, payload: LandingExperienceIn
    ) -> LandingExperienceOut:
        row = await self.landing_repo.update_experience(experience_id, payload.model_dump())
        if not row:
            raise AppError(404, "NOT_FOUND", "Experiencia no encontrada")
        return self._to_experience_out(row)

    async def delete_experience(self, experience_id: int) -> None:
        deleted = await self.landing_repo.delete_experience(experience_id)
        if not deleted:
            raise AppError(404, "NOT_FOUND", "Experiencia no encontrada")

    async def reorder_experiences(
        self, payload: LandingReorderIn
    ) -> list[LandingExperienceOut]:
        existing = await self.landing_repo.list_experiences()
        existing_ids = {item["experience_id"] for item in existing}
        missing = [item_id for item_id in payload.ids if item_id not in existing_ids]
        if missing:
            raise AppError(
                404,
                "NOT_FOUND",
                "Una o más experiencias especificadas no existen",
                [{"field": "ids", "issue": f"not_found:{missing}"}],
            )
        async with self.tx_manager.transaction():
            rows = await self.landing_repo.reorder_experiences(payload.ids)
        return [self._to_experience_out(r) for r in rows]

    # --- Presentations ---
    async def create_presentation(
        self, payload: LandingPresentationIn, public_base_url: str | None = None
    ) -> LandingPresentationOut:
        row = await self.landing_repo.create_presentation(payload.model_dump())
        return self._to_presentation_out(row, public_base_url=public_base_url)

    async def update_presentation(
        self,
        presentation_id: int,
        payload: LandingPresentationIn,
        public_base_url: str | None = None,
    ) -> LandingPresentationOut:
        row = await self.landing_repo.update_presentation(presentation_id, payload.model_dump())
        if not row:
            raise AppError(404, "NOT_FOUND", "Presentación no encontrada")
        return self._to_presentation_out(row, public_base_url=public_base_url)

    async def delete_presentation(self, presentation_id: int) -> None:
        deleted = await self.landing_repo.delete_presentation(presentation_id)
        if not deleted:
            raise AppError(404, "NOT_FOUND", "Presentación no encontrada")

    async def reorder_presentations(
        self, payload: LandingReorderIn, public_base_url: str | None = None
    ) -> list[LandingPresentationOut]:
        existing = await self.landing_repo.list_presentations()
        existing_ids = {item["presentation_id"] for item in existing}
        missing = [item_id for item_id in payload.ids if item_id not in existing_ids]
        if missing:
            raise AppError(
                404,
                "NOT_FOUND",
                "Una o más presentaciones especificadas no existen",
                [{"field": "ids", "issue": f"not_found:{missing}"}],
            )
        async with self.tx_manager.transaction():
            rows = await self.landing_repo.reorder_presentations(payload.ids)
        return [self._to_presentation_out(r, public_base_url=public_base_url) for r in rows]

    # --- Assets ---
    async def upload_asset(
        self,
        filename: str | None,
        content: bytes,
        content_type: str | None,
        public_base_url: str | None = None,
    ) -> LandingAssetOut:
        if not content:
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "El archivo de imagen está vacío",
                [{"field": "file", "issue": "required"}],
            )
        if len(content) > MAX_LANDING_ASSET_BYTES:
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "El archivo excede el tamaño máximo permitido (5 MB)",
                [{"field": "file", "issue": "max_size_exceeded"}],
            )

        normalized_ct = (content_type or "").split(";")[0].strip().lower()
        if normalized_ct not in ALLOWED_LANDING_ASSET_MIME_TYPES:
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "Tipo de imagen no permitido. Usa PNG, JPEG, WebP o SVG.",
                [{"field": "file", "issue": "invalid_format"}],
            )

        safe_filename = (filename or "asset").strip() or "asset"
        uploaded = await self.site_builder.upload_landing_asset(
            filename=safe_filename,
            content=content,
            content_type=normalized_ct,
        )
        return LandingAssetOut(
            filename=uploaded.filename,
            relative_url=uploaded.relative_url,
            preview_url=build_landing_preview_url(
                uploaded.relative_url, public_base_url=public_base_url
            ),
            public_url=uploaded.public_url,
            content_type=uploaded.content_type,
            size_bytes=uploaded.size_bytes,
        )

    async def delete_asset(self, filename: str) -> None:
        if not is_valid_landing_asset_filename(filename):
            raise AppError(
                400,
                "VALIDATION_ERROR",
                "Nombre de archivo de asset inválido",
                [{"field": "filename", "issue": "invalid_format"}],
            )
        await self.site_builder.delete_landing_asset(filename)

    # --- Preview & Publish ---
    async def render_preview(self, asset_base_url: str | None = None) -> str:
        profile = await self.landing_repo.get_profile()
        self._validate_profile_ready(profile)
        tools = await self.landing_repo.list_tools()
        experiences = await self.landing_repo.list_experiences()
        presentations = await self.landing_repo.list_presentations()

        snapshot = build_landing_snapshot(profile, tools, experiences, presentations)
        return await self.site_builder.render_landing_preview(
            snapshot,
            asset_base_url=asset_base_url,
        )

    async def publish(self, admin_id: int) -> LandingPublishOut:
        profile = await self.landing_repo.get_profile()
        self._validate_profile_ready(profile)
        tools = await self.landing_repo.list_tools()
        experiences = await self.landing_repo.list_experiences()
        presentations = await self.landing_repo.list_presentations()

        snapshot = build_landing_snapshot(profile, tools, experiences, presentations)
        built = await self.site_builder.publish_landing(snapshot)

        published_at = datetime.now(timezone.utc)
        async with self.tx_manager.transaction():
            await self.landing_repo.save_publish_metadata(
                public_url=built.public_url,
                checksum_sha256=built.checksum_sha256,
                published_at=published_at,
                admin_id=admin_id,
            )

        return LandingPublishOut(
            public_url=built.public_url,
            checksum_sha256=built.checksum_sha256,
            published_at=published_at,
            created=built.created,
        )
