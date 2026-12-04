from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from fastapi.responses import HTMLResponse

from app.core.dependencies import get_landing_service, get_site_builder
from app.core.exceptions import AppError
from app.core.security import get_current_admin_id
from app.schemas.landing import (
    MAX_LANDING_ASSET_BYTES,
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
    is_valid_landing_asset_filename,
)
from app.services.landing_service import LandingService
from app.services.ports.site_builder import SiteBuilder

router = APIRouter(prefix="/api/v1")


def _resolve_public_base_url(request: Request) -> str:
    configured = getattr(request.app.state, "public_api_base_url", None)
    if configured:
        return str(configured).rstrip("/")

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    if forwarded_proto in {"http", "https"} and forwarded_host:
        return f"{forwarded_proto}://{forwarded_host}".rstrip("/")

    return str(request.base_url).rstrip("/")


# --- Estado completo y perfil ---
@router.get("/admin/landing", response_model=LandingFullOut, tags=["Landing Admin"])
async def get_landing(
    request: Request,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingFullOut:
    public_base_url = _resolve_public_base_url(request)
    return await service.get_full_landing(public_base_url=public_base_url)


@router.put("/admin/landing/profile", response_model=LandingProfileOut, tags=["Landing Admin"])
async def update_landing_profile(
    request: Request,
    payload: LandingProfileUpdateIn,
    admin_id: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingProfileOut:
    public_base_url = _resolve_public_base_url(request)
    return await service.update_profile(
        payload,
        admin_id=admin_id,
        public_base_url=public_base_url,
    )


# --- Herramientas (Stack) ---
@router.patch(
    "/admin/landing/tools/reorder",
    response_model=list[LandingToolOut],
    tags=["Landing Admin"],
)
async def reorder_landing_tools(
    request: Request,
    payload: LandingReorderIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> list[LandingToolOut]:
    public_base_url = _resolve_public_base_url(request)
    return await service.reorder_tools(payload, public_base_url=public_base_url)


@router.post(
    "/admin/landing/tools",
    response_model=LandingToolOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Landing Admin"],
)
async def create_landing_tool(
    request: Request,
    payload: LandingToolIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingToolOut:
    public_base_url = _resolve_public_base_url(request)
    return await service.create_tool(payload, public_base_url=public_base_url)


@router.put(
    "/admin/landing/tools/{toolId}",
    response_model=LandingToolOut,
    tags=["Landing Admin"],
)
async def update_landing_tool(
    request: Request,
    toolId: int,
    payload: LandingToolIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingToolOut:
    public_base_url = _resolve_public_base_url(request)
    return await service.update_tool(toolId, payload, public_base_url=public_base_url)


@router.delete(
    "/admin/landing/tools/{toolId}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Landing Admin"],
)
async def delete_landing_tool(
    toolId: int,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> Response:
    await service.delete_tool(toolId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Experiencia (Proyectos) ---
@router.patch(
    "/admin/landing/experiences/reorder",
    response_model=list[LandingExperienceOut],
    tags=["Landing Admin"],
)
async def reorder_landing_experiences(
    payload: LandingReorderIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> list[LandingExperienceOut]:
    return await service.reorder_experiences(payload)


@router.post(
    "/admin/landing/experiences",
    response_model=LandingExperienceOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Landing Admin"],
)
async def create_landing_experience(
    payload: LandingExperienceIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingExperienceOut:
    return await service.create_experience(payload)


@router.put(
    "/admin/landing/experiences/{experienceId}",
    response_model=LandingExperienceOut,
    tags=["Landing Admin"],
)
async def update_landing_experience(
    experienceId: int,
    payload: LandingExperienceIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingExperienceOut:
    return await service.update_experience(experienceId, payload)


@router.delete(
    "/admin/landing/experiences/{experienceId}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Landing Admin"],
)
async def delete_landing_experience(
    experienceId: int,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> Response:
    await service.delete_experience(experienceId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Presentaciones ---
@router.patch(
    "/admin/landing/presentations/reorder",
    response_model=list[LandingPresentationOut],
    tags=["Landing Admin"],
)
async def reorder_landing_presentations(
    request: Request,
    payload: LandingReorderIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> list[LandingPresentationOut]:
    public_base_url = _resolve_public_base_url(request)
    return await service.reorder_presentations(payload, public_base_url=public_base_url)


@router.post(
    "/admin/landing/presentations",
    response_model=LandingPresentationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Landing Admin"],
)
async def create_landing_presentation(
    request: Request,
    payload: LandingPresentationIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingPresentationOut:
    public_base_url = _resolve_public_base_url(request)
    return await service.create_presentation(payload, public_base_url=public_base_url)


@router.put(
    "/admin/landing/presentations/{presentationId}",
    response_model=LandingPresentationOut,
    tags=["Landing Admin"],
)
async def update_landing_presentation(
    request: Request,
    presentationId: int,
    payload: LandingPresentationIn,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingPresentationOut:
    public_base_url = _resolve_public_base_url(request)
    return await service.update_presentation(
        presentationId,
        payload,
        public_base_url=public_base_url,
    )


@router.delete(
    "/admin/landing/presentations/{presentationId}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Landing Admin"],
)
async def delete_landing_presentation(
    presentationId: int,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> Response:
    await service.delete_presentation(presentationId)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Assets (Imágenes sin Base64) ---
@router.post(
    "/admin/landing/assets",
    response_model=LandingAssetOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Landing Admin"],
)
async def upload_landing_asset(
    request: Request,
    file: UploadFile = File(...),
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingAssetOut:
    content = await file.read(MAX_LANDING_ASSET_BYTES + 1)
    public_base_url = _resolve_public_base_url(request)
    return await service.upload_asset(
        filename=file.filename,
        content=content,
        content_type=file.content_type,
        public_base_url=public_base_url,
    )


@router.delete(
    "/admin/landing/assets/{filename}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Landing Admin"],
)
async def delete_landing_asset(
    filename: str,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> Response:
    await service.delete_asset(filename)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Vista previa y publicación ---
@router.get(
    "/admin/landing/preview",
    response_class=HTMLResponse,
    tags=["Landing Admin"],
)
async def preview_landing(
    request: Request,
    _: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> HTMLResponse:
    base_url = _resolve_public_base_url(request)
    asset_base_url = f"{base_url}/api/v1/public/landing"
    html = await service.render_preview(asset_base_url=asset_base_url)
    return HTMLResponse(
        content=html,
        status_code=status.HTTP_200_OK,
        media_type="text/html; charset=utf-8",
    )


@router.post(
    "/admin/landing/publish",
    response_model=LandingPublishOut,
    tags=["Landing Admin"],
)
async def publish_landing(
    admin_id: int = Depends(get_current_admin_id),
    service: LandingService = Depends(get_landing_service),
) -> LandingPublishOut:
    return await service.publish(admin_id=admin_id)


# --- Proxy público de solo lectura para assets de landing ---
@router.get(
    "/public/landing/assets/{filename}",
    tags=["Landing Público"],
)
async def get_public_landing_asset(
    filename: str,
    site_builder: SiteBuilder = Depends(get_site_builder),
) -> Response:
    if not is_valid_landing_asset_filename(filename):
        raise AppError(
            400,
            "VALIDATION_ERROR",
            "Nombre de archivo de asset inválido",
            [{"field": "filename", "issue": "invalid_format"}],
        )
    content, content_type = await site_builder.get_landing_asset(filename)
    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )
