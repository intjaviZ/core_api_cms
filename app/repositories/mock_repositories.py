import copy
from datetime import datetime, timezone
from app.core.security import hash_password
from app.repositories.interfaces import (
    IAdminRepository, ICategoryRepository, ITemplateRepository,
    IDraftRepository, IPublicationRepository, ILandingRepository
)
from app.schemas.landing import (
    DEFAULT_HERO_NAME,
    DEFAULT_PRIMARY_CTA,
    DEFAULT_SECONDARY_CTA,
)

NOW = datetime.now(timezone.utc)

# --- Estado en memoria (Mock DB) ---
MOCK_DB = {
    "admins": [
        {
            "admin_id": 1,
            "name": "Javier A. Zárate",
            "email": "admin@cms.com",
            "password_hash": hash_password("admin12345"),
            "status": "ACTIVE",
            "created_at": NOW
        }
    ],
    "categories": [
        {
            "category_id": 1,
            "name": "Ingeniería de Software",
            "slug": "ingenieria-de-software",
            "description": "Arquitectura, patrones y backend"
        }
    ],
    "templates": [
        {
            "template_id": 1,
            "name": "Plantilla Minimalista",
            "description": "Diseño limpio para artículos técnicos",
            "html": "<html><head><title>{{title}}</title></head><body><h1>{{title}}</h1><small>{{category}} - {{date}}</small><main>{{content}}</main></body></html>",
            "css": "body { font-family: sans-serif; max-width: 800px; margin: auto; }"
        }
    ],
    "drafts": [
        {
            "draft_id": 1,
            "title": "Introducción a Arquitecturas Limpias en Python",
            "slug": "introduccion-arquitecturas-limpias-python",
            "meta_description": "Guía práctica sobre principios SOLID y separación por capas con FastAPI.",
            "category_id": 1,
            "template_id": 1,
            "content_blocks": [
                {"type": "header", "text": "¿Por qué separar responsabilidades?"},
                {"type": "paragraph", "text": "Desacoplar la base de datos permite evolucionar el sistema sin fricción."}
            ],
            "created_at": NOW,
            "updated_at": NOW
        }
    ],
    "publications": [
        {
            "publication_id": 1,
            "title": "Diseño de Contratos de API REST",
            "slug": "diseno-contratos-api-rest",
            "meta_description": "Buenas prácticas para documentar y versionar APIs en sistemas distribuidos.",
            "category_id": 1,
            "template_id": 1,
            "content_blocks": [
                {"type": "header", "text": "Versionado semántico en rutas"},
                {"type": "paragraph", "text": "El prefijo /api/v1 protege a los consumidores ante cambios incompatibles."}
            ],
            "status": "PUBLISHED",
            "public_url": "https://blog.cms.local/diseno-contratos-api-rest.html",
            "published_at": NOW,
            "archived_at": None
        }
    ],
    "landing_profile": {
        "id": 1,
        "hero_name": DEFAULT_HERO_NAME,
        "h1": "",
        "avatar_image_url": None,
        "meta_description": "",
        "hero_segments": [],
        "hero_primary_cta": copy.deepcopy(DEFAULT_PRIMARY_CTA),
        "hero_secondary_cta": copy.deepcopy(DEFAULT_SECONDARY_CTA),
        "about_paragraphs": [],
        "public_url": None,
        "checksum_sha256": None,
        "published_at": None,
        "updated_at": NOW,
        "updated_by": None,
    },
    "landing_tools": [],
    "landing_experiences": [],
    "landing_presentations": [],
}

class MockAdminRepository(IAdminRepository):
    def get_by_email(self, email: str) -> dict | None:
        return next((a for a in MOCK_DB["admins"] if a["email"] == email), None)

    def get_by_id(self, admin_id: int) -> dict | None:
        return next((a for a in MOCK_DB["admins"] if a["admin_id"] == admin_id), None)

class MockCategoryRepository(ICategoryRepository):
    def get_all(self) -> list[dict]:
        return MOCK_DB["categories"]

    def get_by_id(self, category_id: int) -> dict | None:
        return next((c for c in MOCK_DB["categories"] if c["category_id"] == category_id), None)

    def get_by_slug(self, slug: str) -> dict | None:
        return next((c for c in MOCK_DB["categories"] if c["slug"] == slug), None)

    def create(self, data: dict) -> dict:
        new_id = max((c["category_id"] for c in MOCK_DB["categories"]), default=0) + 1
        record = {"category_id": new_id, **data}
        MOCK_DB["categories"].append(record)
        return record

    def delete(self, category_id: int) -> None:
        MOCK_DB["categories"] = [c for c in MOCK_DB["categories"] if c["category_id"] != category_id]

class MockTemplateRepository(ITemplateRepository):
    def get_all(self) -> list[dict]:
        return MOCK_DB["templates"]

    def get_by_id(self, template_id: int) -> dict | None:
        return next((t for t in MOCK_DB["templates"] if t["template_id"] == template_id), None)

    def create(self, data: dict) -> dict:
        new_id = max((t["template_id"] for t in MOCK_DB["templates"]), default=0) + 1
        record = {"template_id": new_id, **data}
        MOCK_DB["templates"].append(record)
        return record

    def delete(self, template_id: int) -> None:
        MOCK_DB["templates"] = [t for t in MOCK_DB["templates"] if t["template_id"] != template_id]

class MockDraftRepository(IDraftRepository):
    def get_all(self, category_id: int | None = None) -> list[dict]:
        items = MOCK_DB["drafts"]
        if category_id is not None:
            items = [d for d in items if d["category_id"] == category_id]
        return items

    def get_by_id(self, draft_id: int) -> dict | None:
        return next((d for d in MOCK_DB["drafts"] if d["draft_id"] == draft_id), None)

    def get_by_slug(self, slug: str) -> dict | None:
        return next((d for d in MOCK_DB["drafts"] if d["slug"] == slug), None)

    def create(self, data: dict) -> dict:
        new_id = max((d["draft_id"] for d in MOCK_DB["drafts"]), default=0) + 1
        now = datetime.now(timezone.utc)
        record = {"draft_id": new_id, **data, "created_at": now, "updated_at": now}
        MOCK_DB["drafts"].append(record)
        return record

    def update(self, draft_id: int, data: dict) -> dict:
        draft = self.get_by_id(draft_id)
        draft.update({**data, "updated_at": datetime.now(timezone.utc)})
        return draft

    def delete(self, draft_id: int) -> None:
        MOCK_DB["drafts"] = [d for d in MOCK_DB["drafts"] if d["draft_id"] != draft_id]

class MockPublicationRepository(IPublicationRepository):
    def get_all(self, status: str | None = None, category_id: int | None = None) -> list[dict]:
        items = MOCK_DB["publications"]
        if status is not None:
            items = [p for p in items if p["status"] == status]
        if category_id is not None:
            items = [p for p in items if p["category_id"] == category_id]
        return items

    def get_by_id(self, publication_id: int) -> dict | None:
        return next((p for p in MOCK_DB["publications"] if p["publication_id"] == publication_id), None)

    def get_by_slug(self, slug: str) -> dict | None:
        return next((p for p in MOCK_DB["publications"] if p["slug"] == slug), None)

    def create(self, data: dict) -> dict:
        new_id = max((p["publication_id"] for p in MOCK_DB["publications"]), default=0) + 1
        record = {"publication_id": new_id, **data}
        MOCK_DB["publications"].append(record)
        return record

    def update_status(self, publication_id: int, status: str, archived_at=None) -> dict:
        pub = self.get_by_id(publication_id)
        pub["status"] = status
        pub["archived_at"] = archived_at
        return pub


class MockLandingRepository(ILandingRepository):
    async def get_profile(self) -> dict:
        return copy.deepcopy(MOCK_DB["landing_profile"])

    async def update_profile(self, data: dict, admin_id: int | None = None) -> dict:
        MOCK_DB["landing_profile"].update(
            {
                "hero_name": data["hero_name"],
                "h1": data["h1"],
                "avatar_image_url": data.get("avatar_image_url"),
                "meta_description": data.get("meta_description", ""),
                "hero_segments": copy.deepcopy(data["hero_segments"]),
                "hero_primary_cta": copy.deepcopy(data["hero_primary_cta"]),
                "hero_secondary_cta": copy.deepcopy(data["hero_secondary_cta"]),
                "about_paragraphs": list(data["about_paragraphs"]),
                "updated_at": datetime.now(timezone.utc),
                "updated_by": admin_id,
            }
        )
        return copy.deepcopy(MOCK_DB["landing_profile"])

    async def save_publish_metadata(
        self,
        public_url: str,
        checksum_sha256: str,
        published_at,
        admin_id: int | None = None,
    ) -> dict:
        MOCK_DB["landing_profile"].update(
            {
                "public_url": public_url,
                "checksum_sha256": checksum_sha256,
                "published_at": published_at,
                "updated_by": admin_id,
            }
        )
        return copy.deepcopy(MOCK_DB["landing_profile"])

    async def list_tools(self) -> list[dict]:
        return [
            copy.deepcopy(t)
            for t in sorted(
                MOCK_DB["landing_tools"],
                key=lambda item: (item["sort_order"], item["tool_id"]),
            )
        ]

    async def get_tool(self, tool_id: int) -> dict | None:
        item = next((t for t in MOCK_DB["landing_tools"] if t["tool_id"] == tool_id), None)
        return copy.deepcopy(item) if item else None

    async def create_tool(self, data: dict) -> dict:
        new_id = max((t["tool_id"] for t in MOCK_DB["landing_tools"]), default=0) + 1
        now = datetime.now(timezone.utc)
        rec = {
            "tool_id": new_id,
            "name": data["name"],
            "image_url": data["image_url"],
            "sort_order": data.get("sort_order", 0),
            "created_at": now,
            "updated_at": now,
        }
        MOCK_DB["landing_tools"].append(rec)
        return copy.deepcopy(rec)

    async def update_tool(self, tool_id: int, data: dict) -> dict | None:
        item = next((t for t in MOCK_DB["landing_tools"] if t["tool_id"] == tool_id), None)
        if not item:
            return None
        item.update(
            {
                "name": data["name"],
                "image_url": data["image_url"],
                "sort_order": data.get("sort_order", 0),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return copy.deepcopy(item)

    async def delete_tool(self, tool_id: int) -> bool:
        before = len(MOCK_DB["landing_tools"])
        MOCK_DB["landing_tools"] = [
            t for t in MOCK_DB["landing_tools"] if t["tool_id"] != tool_id
        ]
        return len(MOCK_DB["landing_tools"]) < before

    async def reorder_tools(self, ids: list[int]) -> list[dict]:
        for sort_order, tool_id in enumerate(ids):
            for item in MOCK_DB["landing_tools"]:
                if item["tool_id"] == tool_id:
                    item["sort_order"] = sort_order
                    item["updated_at"] = datetime.now(timezone.utc)
        return await self.list_tools()

    async def list_experiences(self) -> list[dict]:
        return [
            copy.deepcopy(e)
            for e in sorted(
                MOCK_DB["landing_experiences"],
                key=lambda item: (item["sort_order"], item["experience_id"]),
            )
        ]

    async def get_experience(self, experience_id: int) -> dict | None:
        item = next(
            (e for e in MOCK_DB["landing_experiences"] if e["experience_id"] == experience_id),
            None,
        )
        return copy.deepcopy(item) if item else None

    async def create_experience(self, data: dict) -> dict:
        new_id = max((e["experience_id"] for e in MOCK_DB["landing_experiences"]), default=0) + 1
        now = datetime.now(timezone.utc)
        rec = {
            "experience_id": new_id,
            "title": data["title"],
            "project_url": data["project_url"],
            "year": data["year"],
            "description": data["description"],
            "technologies": list(data.get("technologies", [])),
            "sort_order": data.get("sort_order", 0),
            "created_at": now,
            "updated_at": now,
        }
        MOCK_DB["landing_experiences"].append(rec)
        return copy.deepcopy(rec)

    async def update_experience(self, experience_id: int, data: dict) -> dict | None:
        item = next(
            (e for e in MOCK_DB["landing_experiences"] if e["experience_id"] == experience_id),
            None,
        )
        if not item:
            return None
        item.update(
            {
                "title": data["title"],
                "project_url": data["project_url"],
                "year": data["year"],
                "description": data["description"],
                "technologies": list(data.get("technologies", [])),
                "sort_order": data.get("sort_order", 0),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return copy.deepcopy(item)

    async def delete_experience(self, experience_id: int) -> bool:
        before = len(MOCK_DB["landing_experiences"])
        MOCK_DB["landing_experiences"] = [
            e for e in MOCK_DB["landing_experiences"] if e["experience_id"] != experience_id
        ]
        return len(MOCK_DB["landing_experiences"]) < before

    async def reorder_experiences(self, ids: list[int]) -> list[dict]:
        for sort_order, experience_id in enumerate(ids):
            for item in MOCK_DB["landing_experiences"]:
                if item["experience_id"] == experience_id:
                    item["sort_order"] = sort_order
                    item["updated_at"] = datetime.now(timezone.utc)
        return await self.list_experiences()

    async def list_presentations(self) -> list[dict]:
        return [
            copy.deepcopy(p)
            for p in sorted(
                MOCK_DB["landing_presentations"],
                key=lambda item: (item["sort_order"], item["presentation_id"]),
            )
        ]

    async def get_presentation(self, presentation_id: int) -> dict | None:
        item = next(
            (p for p in MOCK_DB["landing_presentations"] if p["presentation_id"] == presentation_id),
            None,
        )
        return copy.deepcopy(item) if item else None

    async def create_presentation(self, data: dict) -> dict:
        new_id = max(
            (p["presentation_id"] for p in MOCK_DB["landing_presentations"]), default=0
        ) + 1
        now = datetime.now(timezone.utc)
        rec = {
            "presentation_id": new_id,
            "name": data["name"],
            "event_type": data["event_type"],
            "description": data["description"],
            "image_url": data["image_url"],
            "sort_order": data.get("sort_order", 0),
            "created_at": now,
            "updated_at": now,
        }
        MOCK_DB["landing_presentations"].append(rec)
        return copy.deepcopy(rec)

    async def update_presentation(self, presentation_id: int, data: dict) -> dict | None:
        item = next(
            (p for p in MOCK_DB["landing_presentations"] if p["presentation_id"] == presentation_id),
            None,
        )
        if not item:
            return None
        item.update(
            {
                "name": data["name"],
                "event_type": data["event_type"],
                "description": data["description"],
                "image_url": data["image_url"],
                "sort_order": data.get("sort_order", 0),
                "updated_at": datetime.now(timezone.utc),
            }
        )
        return copy.deepcopy(item)

    async def delete_presentation(self, presentation_id: int) -> bool:
        before = len(MOCK_DB["landing_presentations"])
        MOCK_DB["landing_presentations"] = [
            p for p in MOCK_DB["landing_presentations"] if p["presentation_id"] != presentation_id
        ]
        return len(MOCK_DB["landing_presentations"]) < before

    async def reorder_presentations(self, ids: list[int]) -> list[dict]:
        for sort_order, presentation_id in enumerate(ids):
            for item in MOCK_DB["landing_presentations"]:
                if item["presentation_id"] == presentation_id:
                    item["sort_order"] = sort_order
                    item["updated_at"] = datetime.now(timezone.utc)
        return await self.list_presentations()
