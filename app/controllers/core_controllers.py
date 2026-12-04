from app.schemas.models import (
    LoginIn,
    GoogleLoginIn,
    CategoryIn,
    TemplateIn,
    TemplateOut,
    DraftIn,
    DraftSummaryOut,
    PublicationSummaryOut,
    PublicationStatusPatchIn,
)
from app.services.core_services import (
    AuthService,
    CategoryService,
    TemplateService,
    ContentService,
)


def paginate(items: list, page: int, limit: int, schema_cls=None) -> dict:
    total = len(items)
    start = (page - 1) * limit
    sliced = items[start : start + limit]
    if schema_cls:
        sliced = [schema_cls(**item).model_dump() for item in sliced]
    return {
        "data": sliced,
        "pagination": {"page": page, "limit": limit, "total": total},
    }


class CoreController:
    def __init__(
        self,
        auth_service: AuthService,
        category_service: CategoryService,
        template_service: TemplateService,
        content_service: ContentService,
    ):
        self.auth_service = auth_service
        self.category_service = category_service
        self.template_service = template_service
        self.content_service = content_service

    # Auth
    async def login(self, payload: LoginIn) -> dict:
        return await self.auth_service.login(payload.email, payload.password)

    async def login_with_google(self, payload: GoogleLoginIn) -> dict:
        return await self.auth_service.login_with_google(payload.id_token)

    # Categories
    async def create_category(self, payload: CategoryIn) -> dict:
        return await self.category_service.create_category(payload.model_dump())

    async def list_categories(self, page: int, limit: int) -> dict:
        items = await self.category_service.list_categories()
        return paginate(items, page, limit)

    async def delete_category(self, category_id: int) -> None:
        await self.category_service.delete_category(category_id)

    # Templates
    async def create_template(self, payload: TemplateIn) -> dict:
        return await self.template_service.create_template(payload.model_dump())

    async def list_templates(self, page: int, limit: int) -> dict:
        items = await self.template_service.list_templates()
        return paginate(items, page, limit, TemplateOut)

    async def delete_template(self, template_id: int) -> None:
        await self.template_service.delete_template(template_id)

    # Drafts
    async def create_draft(self, payload: DraftIn) -> dict:
        return await self.content_service.create_draft(payload.model_dump())

    async def list_drafts(self, page: int, limit: int, category_id: int | None) -> dict:
        items = await self.content_service.list_drafts(category_id)
        return paginate(items, page, limit, DraftSummaryOut)

    async def get_draft(self, draft_id: int) -> dict:
        return await self.content_service.get_draft(draft_id)

    async def update_draft(self, draft_id: int, payload: DraftIn) -> dict:
        return await self.content_service.update_draft(draft_id, payload.model_dump())

    async def delete_draft(self, draft_id: int) -> None:
        await self.content_service.delete_draft(draft_id)

    async def preview_draft(self, draft_id: int, admin_id: int | None = None) -> str:
        return await self.content_service.preview_draft_html(draft_id, admin_id=admin_id)

    async def publish_draft(self, draft_id: int, admin_id: int | None = None) -> dict:
        return await self.content_service.publish_draft(draft_id, admin_id=admin_id)

    # Publications (Admin)
    async def list_publications(self, page: int, limit: int, status: str | None) -> dict:
        items = await self.content_service.list_publications(status=status)
        return paginate(items, page, limit, PublicationSummaryOut)

    async def get_publication(self, publication_id: int) -> dict:
        return await self.content_service.get_publication(publication_id)

    async def patch_publication_status(
        self, publication_id: int, payload: PublicationStatusPatchIn
    ) -> dict:
        return await self.content_service.change_publication_status(
            publication_id, payload.status.value
        )

    # Public (Usuario)
    async def list_public_publications(
        self, category: str | None, page: int, limit: int
    ) -> dict:
        items = await self.content_service.get_public_publications(category_slug=category)
        return paginate(items, page, limit, PublicationSummaryOut)

    async def get_public_publication(self, slug: str) -> dict:
        return await self.content_service.get_public_publication_by_slug(slug)

    async def list_public_categories(self) -> dict:
        return {"data": await self.category_service.list_categories()}
