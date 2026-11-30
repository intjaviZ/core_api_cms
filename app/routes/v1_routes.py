from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import HTMLResponse
from app.core.security import get_current_admin_id
from app.schemas.models import (
    LoginIn, LoginOut, CategoryIn, CategoryOut, TemplateIn, TemplateOut,
    DraftIn, DraftOut, PublicationOut, PublicationStatusPatchIn, PublicationStatus
)
from app.repositories.admin_repository import PgAdminRepository
from app.repositories.category_repository import PgCategoryRepository
from app.repositories.draft_repository import PgDraftRepository
from app.repositories.publication_repository import PgPublicationRepository
from app.repositories.template_repository import PgTemplateRepository
from app.services.core_services import (
    AuthService, CategoryService, TemplateService, ContentService
)
from app.controllers.core_controllers import CoreController

router = APIRouter(prefix="/api/v1")

# --- Contenedor de Inyección de Dependencias (DIP) ---
def get_controller() -> CoreController:
    admin_repo = PgAdminRepository()
    cat_repo = PgCategoryRepository()
    tpl_repo = PgTemplateRepository()
    draft_repo = PgDraftRepository()
    pub_repo = PgPublicationRepository()

    return CoreController(
        auth_service=AuthService(admin_repo),
        category_service=CategoryService(cat_repo, draft_repo, pub_repo),
        template_service=TemplateService(tpl_repo, draft_repo, pub_repo),
        content_service=ContentService(draft_repo, pub_repo, cat_repo, tpl_repo)
    )

# --- C1: Auth ---
@router.post("/auth/login", response_model=LoginOut, tags=["Accesos"])
def login(payload: LoginIn, ctrl: CoreController = Depends(get_controller)):
    return ctrl.login(payload)

# --- C9, C10, C13: Categorías ---
@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED, tags=["Categorías"])
def create_category(
    payload: CategoryIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.create_category(payload)

@router.get("/categories", tags=["Categorías"])
def list_categories(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.list_categories(page, limit)

@router.delete("/categories/{categoryId}", status_code=status.HTTP_204_NO_CONTENT, tags=["Categorías"])
def delete_category(
    categoryId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    ctrl.delete_category(categoryId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# --- C14, C15, C18: Plantillas ---
@router.post("/templates", response_model=TemplateOut, status_code=status.HTTP_201_CREATED, tags=["Plantillas"])
def create_template(
    payload: TemplateIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.create_template(payload)

@router.get("/templates", tags=["Plantillas"])
def list_templates(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.list_templates(page, limit)

@router.delete("/templates/{templateId}", status_code=status.HTTP_204_NO_CONTENT, tags=["Plantillas"])
def delete_template(
    templateId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    ctrl.delete_template(templateId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# --- C19 a C25: Borradores ---
@router.post("/drafts", response_model=DraftOut, status_code=status.HTTP_201_CREATED, tags=["Borradores"])
def create_draft(
    payload: DraftIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.create_draft(payload)

@router.get("/drafts", tags=["Borradores"])
def list_drafts(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    category_id: int | None = Query(None),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.list_drafts(page, limit, category_id)

@router.get("/drafts/{draftId}", response_model=DraftOut, tags=["Borradores"])
def get_draft(
    draftId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.get_draft(draftId)

@router.put("/drafts/{draftId}", response_model=DraftOut, tags=["Borradores"])
def update_draft(
    draftId: int,
    payload: DraftIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.update_draft(draftId, payload)

@router.delete("/drafts/{draftId}", status_code=status.HTTP_204_NO_CONTENT, tags=["Borradores"])
def delete_draft(
    draftId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    ctrl.delete_draft(draftId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/drafts/{draftId}/preview", response_class=HTMLResponse, tags=["Borradores"])
def preview_draft(
    draftId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return HTMLResponse(content=ctrl.preview_draft(draftId), status_code=status.HTTP_200_OK)

@router.post("/drafts/{draftId}/publish", response_model=PublicationOut, status_code=status.HTTP_201_CREATED, tags=["Borradores"])
def publish_draft(
    draftId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.publish_draft(draftId)

# --- C26 a C28: Publicaciones (Admin) ---
@router.get("/publications", tags=["Publicaciones"])
def list_publications(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    status: PublicationStatus | None = Query(None),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    status_val = status.value if status else None
    return ctrl.list_publications(page, limit, status_val)

@router.get("/publications/{publicationId}", response_model=PublicationOut, tags=["Publicaciones"])
def get_publication(
    publicationId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.get_publication(publicationId)

@router.patch("/publications/{publicationId}", response_model=PublicationOut, tags=["Publicaciones"])
def patch_publication(
    publicationId: int,
    payload: PublicationStatusPatchIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.patch_publication_status(publicationId, payload)

# --- C29 a C31: Lectura Pública (H1) ---
@router.get("/public/publications", tags=["Lectura Pública"])
def list_public_publications(
    category: str | None = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    ctrl: CoreController = Depends(get_controller)
):
    return ctrl.list_public_publications(category, page, limit)

@router.get("/public/publications/{slug}", response_model=PublicationOut, tags=["Lectura Pública"])
def get_public_publication(slug: str, ctrl: CoreController = Depends(get_controller)):
    return ctrl.get_public_publication(slug)

@router.get("/public/categories", tags=["Lectura Pública"])
def list_public_categories(ctrl: CoreController = Depends(get_controller)):
    return ctrl.list_public_categories()