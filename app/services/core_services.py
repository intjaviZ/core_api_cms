from datetime import datetime, timezone
from app.core.exceptions import AppError
from app.core.security import verify_password, create_tokens
from app.repositories.interfaces import (
    IAdminRepository, ICategoryRepository, ITemplateRepository,
    IDraftRepository, IPublicationRepository
)

class AuthService:
    def __init__(self, admin_repo: IAdminRepository):
        self.admin_repo = admin_repo

    def login(self, email: str, password: str) -> dict:
        admin = self.admin_repo.get_by_email(email)
        if not admin or not verify_password(password, admin["password_hash"]):
            raise AppError(401, "UNAUTHORIZED", "Credenciales inválidas")
        if admin["status"] == "INACTIVE":
            raise AppError(403, "ACCOUNT_DISABLED", "La cuenta de administrador está inactiva")
        
        tokens = create_tokens(admin["admin_id"], admin["email"])
        return {**tokens, "admin": admin}

class CategoryService:
    def __init__(
        self,
        category_repo: ICategoryRepository,
        draft_repo: IDraftRepository,
        pub_repo: IPublicationRepository
    ):
        self.category_repo = category_repo
        self.draft_repo = draft_repo
        self.pub_repo = pub_repo

    def list_categories(self) -> list[dict]:
        return self.category_repo.get_all()

    def create_category(self, data: dict) -> dict:
        if self.category_repo.get_by_slug(data["slug"]):
            raise AppError(409, "CONFLICT", f"El slug '{data['slug']}' ya existe en categorías")
        return self.category_repo.create(data)

    def delete_category(self, category_id: int) -> None:
        if not self.category_repo.get_by_id(category_id):
            raise AppError(404, "NOT_FOUND", "Categoría no encontrada")
        # Regla 7: No eliminar si está en uso
        in_drafts = any(d["category_id"] == category_id for d in self.draft_repo.get_all())
        in_pubs = any(p["category_id"] == category_id for p in self.pub_repo.get_all())
        if in_drafts or in_pubs:
            raise AppError(409, "CONFLICT", "No se puede eliminar una categoría en uso")
        self.category_repo.delete(category_id)

class TemplateService:
    def __init__(
        self,
        template_repo: ITemplateRepository,
        draft_repo: IDraftRepository,
        pub_repo: IPublicationRepository
    ):
        self.template_repo = template_repo
        self.draft_repo = draft_repo
        self.pub_repo = pub_repo

    def list_templates(self) -> list[dict]:
        return self.template_repo.get_all()

    def create_template(self, data: dict) -> dict:
        return self.template_repo.create(data)

    def delete_template(self, template_id: int) -> None:
        if not self.template_repo.get_by_id(template_id):
            raise AppError(404, "NOT_FOUND", "Plantilla no encontrada")
        # Regla 7: No eliminar si está en uso
        in_drafts = any(d["template_id"] == template_id for d in self.draft_repo.get_all())
        in_pubs = any(p["template_id"] == template_id for p in self.pub_repo.get_all())
        if in_drafts or in_pubs:
            raise AppError(409, "CONFLICT", "No se puede eliminar una plantilla en uso")
        self.template_repo.delete(template_id)

class ContentService:
    def __init__(
        self,
        draft_repo: IDraftRepository,
        pub_repo: IPublicationRepository,
        category_repo: ICategoryRepository,
        template_repo: ITemplateRepository
    ):
        self.draft_repo = draft_repo
        self.pub_repo = pub_repo
        self.category_repo = category_repo
        self.template_repo = template_repo

    def _ensure_unique_slug(self, slug: str, exclude_draft_id: int | None = None) -> None:
        # Regla 1: El slug es único entre todos los borradores y publicaciones
        existing_draft = self.draft_repo.get_by_slug(slug)
        if existing_draft and existing_draft["draft_id"] != exclude_draft_id:
            raise AppError(409, "CONFLICT", f"El slug '{slug}' ya está en uso por otro borrador")
        if self.pub_repo.get_by_slug(slug):
            raise AppError(409, "CONFLICT", f"El slug '{slug}' ya está en uso por una publicación")

    def create_draft(self, data: dict) -> dict:
        self._ensure_unique_slug(data["slug"])
        if not self.category_repo.get_by_id(data["category_id"]):
            raise AppError(400, "VALIDATION_ERROR", "La categoría especificada no existe")
        if not self.template_repo.get_by_id(data["template_id"]):
            raise AppError(400, "VALIDATION_ERROR", "La plantilla especificada no existe")
        return self.draft_repo.create(data)

    def list_drafts(self, category_id: int | None = None) -> list[dict]:
        return self.draft_repo.get_all(category_id=category_id)

    def get_draft(self, draft_id: int) -> dict:
        draft = self.draft_repo.get_by_id(draft_id)
        if not draft:
            raise AppError(404, "NOT_FOUND", "Borrador no encontrado")
        return draft

    def update_draft(self, draft_id: int, data: dict) -> dict:
        self.get_draft(draft_id)
        self._ensure_unique_slug(data["slug"], exclude_draft_id=draft_id)
        return self.draft_repo.update(draft_id, data)

    def delete_draft(self, draft_id: int) -> None:
        self.get_draft(draft_id)
        self.draft_repo.delete(draft_id)

    def preview_draft_html(self, draft_id: int) -> str:
        """Simula la llamada a B4 (POST /build/preview) en memoria para C24."""
        draft = self.get_draft(draft_id)
        template = self.template_repo.get_by_id(draft["template_id"])
        category = self.category_repo.get_by_id(draft["category_id"])
        html = template["html"] if template else "<html><body>{{content}}</body></html>"
        rendered_blocks = "".join(f"<p>{b.get('text', '')}</p>" for b in draft["content_blocks"])
        return (
            html.replace("{{title}}", draft["title"])
                .replace("{{category}}", category["name"] if category else "")
                .replace("{{date}}", draft["updated_at"].isoformat())
                .replace("{{meta_description}}", draft["meta_description"])
                .replace("{{content}}", rendered_blocks)
        )

    def publish_draft(self, draft_id: int) -> dict:
        """Ejecuta C25 validando la Regla 3 y la Regla 4."""
        draft = self.get_draft(draft_id)
        details = []
        if len(draft["title"]) > 70:
            details.append({"field": "title", "issue": "max_length_70"})
        if len(draft["meta_description"]) > 160:
            details.append({"field": "meta_description", "issue": "max_length_160"})
        if not self.category_repo.get_by_id(draft["category_id"]):
            details.append({"field": "category_id", "issue": "not_found"})
        if not self.template_repo.get_by_id(draft["template_id"]):
            details.append({"field": "template_id", "issue": "not_found"})
        if len(draft["content_blocks"]) < 1:
            details.append({"field": "content_blocks", "issue": "min_items_1"})

        if details:
            raise AppError(400, "VALIDATION_ERROR", "El borrador no cumple los requisitos para publicarse", details)

        now = datetime.now(timezone.utc)
        pub_data = {
            "title": draft["title"],
            "slug": draft["slug"],
            "meta_description": draft["meta_description"],
            "category_id": draft["category_id"],
            "template_id": draft["template_id"],
            "content_blocks": draft["content_blocks"],
            "status": "PUBLISHED",
            "public_url": f"https://blog.cms.local/{draft['slug']}.html",
            "published_at": now,
            "archived_at": None
        }
        # Regla 4: Se crea la publicación y se elimina el borrador
        publication = self.pub_repo.create(pub_data)
        self.draft_repo.delete(draft_id)
        return publication

    def list_publications(self, status: str | None = None, category_id: int | None = None) -> list[dict]:
        return self.pub_repo.get_all(status=status, category_id=category_id)

    def get_publication(self, publication_id: int) -> dict:
        pub = self.pub_repo.get_by_id(publication_id)
        if not pub:
            raise AppError(404, "NOT_FOUND", "Publicación no encontrada")
        return pub

    def change_publication_status(self, publication_id: int, new_status: str) -> dict:
        """Ejecuta C28 (Archivar / Restaurar)."""
        pub = self.get_publication(publication_id)
        if pub["status"] == new_status:
            raise AppError(409, "CONFLICT", f"La publicación ya se encuentra en estado {new_status}")
        archived_at = datetime.now(timezone.utc) if new_status == "ARCHIVED" else None
        return self.pub_repo.update_status(publication_id, new_status, archived_at)

    def get_public_publications(self, category_slug: str | None = None) -> list[dict]:
        category_id = None
        if category_slug:
            cat = self.category_repo.get_by_slug(category_slug)
            if not cat:
                return []
            category_id = cat["category_id"]
        return self.pub_repo.get_all(status="PUBLISHED", category_id=category_id)

    def get_public_publication_by_slug(self, slug: str) -> dict:
        pub = self.pub_repo.get_by_slug(slug)
        if not pub or pub["status"] != "PUBLISHED":
            raise AppError(404, "NOT_FOUND", "Publicación no encontrada")
        return pub