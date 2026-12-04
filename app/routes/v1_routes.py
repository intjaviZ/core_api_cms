from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import HTMLResponse
from app.core.security import get_current_admin_id
from app.schemas.models import (
    LoginIn, GoogleLoginIn, LoginOut, CategoryIn, CategoryOut, TemplateIn, TemplateOut,
    DraftIn, DraftOut, PublicationOut, PublicationStatusPatchIn, PublicationStatus
)
from app.core.dependencies import get_controller
from app.controllers.core_controllers import CoreController

router = APIRouter(prefix="/api/v1")

# --- Contenedor de Inyección de Dependencias (DIP) ---

# --- C1: Auth ---
@router.post("/auth/login", response_model=LoginOut, tags=["Accesos"])
async def login(payload: LoginIn, ctrl: CoreController = Depends(get_controller)):
    return await ctrl.login(payload)


@router.post("/auth/google", response_model=LoginOut, tags=["Accesos"])
async def login_with_google(
    payload: GoogleLoginIn,
    ctrl: CoreController = Depends(get_controller),
):
    return await ctrl.login_with_google(payload)

# --- C9, C10, C13: Categorías ---
@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED, tags=["Categorías"])
async def create_category(
    payload: CategoryIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.create_category(payload)

@router.get("/categories", tags=["Categorías"])
async def list_categories(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.list_categories(page, limit)

@router.delete("/categories/{categoryId}", status_code=status.HTTP_204_NO_CONTENT, tags=["Categorías"])
async def delete_category(
    categoryId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    await ctrl.delete_category(categoryId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# --- C14, C15, C18: Plantillas ---
@router.post("/templates", response_model=TemplateOut, status_code=status.HTTP_201_CREATED, tags=["Plantillas"])
async def create_template(
    payload: TemplateIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.create_template(payload)

@router.get("/templates", tags=["Plantillas"])
async def list_templates(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.list_templates(page, limit)

@router.delete("/templates/{templateId}", status_code=status.HTTP_204_NO_CONTENT, tags=["Plantillas"])
async def delete_template(
    templateId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    await ctrl.delete_template(templateId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# --- C19 a C25: Borradores ---
@router.post("/drafts", response_model=DraftOut, status_code=status.HTTP_201_CREATED, tags=["Borradores"])
async def create_draft(
    payload: DraftIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.create_draft(payload)

@router.get("/drafts", tags=["Borradores"])
async def list_drafts(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    category_id: int | None = Query(None),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.list_drafts(page, limit, category_id)

@router.get("/drafts/{draftId}", response_model=DraftOut, tags=["Borradores"])
async def get_draft(
    draftId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.get_draft(draftId)

@router.put("/drafts/{draftId}", response_model=DraftOut, tags=["Borradores"])
async def update_draft(
    draftId: int,
    payload: DraftIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.update_draft(draftId, payload)

@router.delete("/drafts/{draftId}", status_code=status.HTTP_204_NO_CONTENT, tags=["Borradores"])
async def delete_draft(
    draftId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    await ctrl.delete_draft(draftId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/drafts/{draftId}/preview", response_class=HTMLResponse, tags=["Borradores"])
async def preview_draft(
    draftId: int,
    admin_id: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return HTMLResponse(
        content=await ctrl.preview_draft(draftId, admin_id=admin_id),
        status_code=status.HTTP_200_OK,
        media_type="text/html; charset=utf-8",
    )

@router.post("/drafts/{draftId}/publish", response_model=PublicationOut, status_code=status.HTTP_201_CREATED, tags=["Borradores"])
async def publish_draft(
    draftId: int,
    admin_id: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.publish_draft(draftId, admin_id=admin_id)

# --- C26 a C28: Publicaciones (Admin) ---
@router.get("/publications", tags=["Publicaciones"])
async def list_publications(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    status: PublicationStatus | None = Query(None),
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    status_val = status.value if status else None
    return await ctrl.list_publications(page, limit, status_val)

@router.get("/publications/{publicationId}", response_model=PublicationOut, tags=["Publicaciones"])
async def get_publication(
    publicationId: int,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.get_publication(publicationId)

@router.patch("/publications/{publicationId}", response_model=PublicationOut, tags=["Publicaciones"])
async def patch_publication(
    publicationId: int,
    payload: PublicationStatusPatchIn,
    _: int = Depends(get_current_admin_id),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.patch_publication_status(publicationId, payload)

# --- C29 a C31: Lectura Pública (H1) ---
@router.get("/public/publications", tags=["Lectura Pública"])
async def list_public_publications(
    category: str | None = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    ctrl: CoreController = Depends(get_controller)
):
    return await ctrl.list_public_publications(category, page, limit)

@router.get("/public/publications/{slug}", response_model=PublicationOut, tags=["Lectura Pública"])
async def get_public_publication(slug: str, ctrl: CoreController = Depends(get_controller)):
    return await ctrl.get_public_publication(slug)

@router.get("/public/categories", tags=["Lectura Pública"])
async def list_public_categories(ctrl: CoreController = Depends(get_controller)):
    return await ctrl.list_public_categories()