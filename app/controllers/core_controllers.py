from app.schemas.models import (
    LoginIn, CategoryIn, TemplateIn, DraftIn, DraftSummaryOut,
    PublicationSummaryOut, PublicationStatusPatchIn
)
from app.services.core_services import (
    AuthService, CategoryService, TemplateService, ContentService
)

def paginate(items: list, page: int, limit: int, schema_cls=None) -> dict:
    total = len(items)
    start = (page - 1) * limit
    sliced = items[start : start + limit]
    if schema_cls:
        sliced = [schema_cls(**item).model_dump() for item in sliced]
    return {
        "data": sliced,
        "pagination": {"page": page, "limit": limit, "total": total}
    }

class CoreController:
    def __init__(
        self,
        auth_service: AuthService,
        category_service: CategoryService,
        template_service: TemplateService,
        content_service: ContentService
    ):
        self.auth_service = auth_service
        self.category_service = category_service
        self.template_service = template_service
        self.content_service = content_service

    # Auth
    def login(self, payload: LoginIn) -> dict:
        return self.auth_service.login(payload.email, payload.password)

    # Categories
    def create_category(self, payload: CategoryIn) -> dict:
        return self.category_service.create_category(payload.model_dump())

    def list_categories(self, page: int, limit: int) -> dict:
        items = self.category_service.list_categories()
        return paginate(items, page, limit)

    def delete_category(self, category_id: int) -> None:
        self.category_service.delete_category(category_id)

    # Templates
    def create_template(self, payload: TemplateIn) -> dict:
        return self.template_service.create_template(payload.model_dump())

    def list_templates(self, page: int, limit: int) -> dict:
        items = self.template_service.list_templates()
        return paginate(items, page, limit)

    def delete_template(self, template_id: int) -> None:
        self.template_service.delete_template(template_id)

    # Drafts
    def create_draft(self, payload: DraftIn) -> dict:
        return self.content_service.create_draft(payload.model_dump())

    def list_drafts(self, page: int, limit: int, category_id: int | None) -> dict:
        items = self.content_service.list_drafts(category_id)
        return paginate(items, page, limit, DraftSummaryOut)

    def get_draft(self, draft_id: int) -> dict:
        return self.content_service.get_draft(draft_id)

    def update_draft(self, draft_id: int, payload: DraftIn) -> dict:
        return self.content_service.update_draft(draft_id, payload.model_dump())

    def delete_draft(self, draft_id: int) -> None:
        self.content_service.delete_draft(draft_id)

    def preview_draft(self, draft_id: int) -> str:
        return self.content_service.preview_draft_html(draft_id)

    def publish_draft(self, draft_id: int) -> dict:
        return self.content_service.publish_draft(draft_id)

    # Publications (Admin)
    def list_publications(self, page: int, limit: int, status: str | None) -> dict:
        items = self.content_service.list_publications(status=status)
        return paginate(items, page, limit, PublicationSummaryOut)

    def get_publication(self, publication_id: int) -> dict:
        return self.content_service.get_publication(publication_id)

    def patch_publication_status(self, publication_id: int, payload: PublicationStatusPatchIn) -> dict:
        return self.content_service.change_publication_status(publication_id, payload.status.value)

    # Public (Usuario)
    def list_public_publications(self, category: str | None, page: int, limit: int) -> dict:
        items = self.content_service.get_public_publications(category_slug=category)
        return paginate(items, page, limit, PublicationSummaryOut)

    def get_public_publication(self, slug: str) -> dict:
        return self.content_service.get_public_publication_by_slug(slug)

    def list_public_categories(self) -> dict:
        return {"data": self.category_service.list_categories()}