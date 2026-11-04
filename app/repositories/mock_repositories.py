from datetime import datetime, timezone
from app.core.security import hash_password
from app.repositories.interfaces import (
    IAdminRepository, ICategoryRepository, ITemplateRepository,
    IDraftRepository, IPublicationRepository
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
    ]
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