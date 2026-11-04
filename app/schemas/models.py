from datetime import datetime
from enum import Enum
from typing import Annotated, Literal, Union
from pydantic import BaseModel, EmailStr, Field

# --- Enumerados ---
class PublicationStatus(str, Enum):
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"

class AdminStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"

# --- Bloques de contenido ---
class TextBlock(BaseModel):
    type: Literal["header", "paragraph", "quote"]
    text: str = Field(..., min_length=1)

class ImageBlock(BaseModel):
    type: Literal["image"]
    url: str = Field(..., pattern=r"^https://.+")
    alt: str

class ListBlock(BaseModel):
    type: Literal["list"]
    items: list[str] = Field(..., min_length=1)
    ordered: bool

ContentBlock = Annotated[
    Union[TextBlock, ImageBlock, ListBlock],
    Field(discriminator="type")
]

SlugStr = Annotated[str, Field(pattern=r"^[a-z0-9-]+$", max_length=80)]

# --- Paginación ---
class PaginationMeta(BaseModel):
    page: int
    limit: int
    total: int

# --- Auth & Admin ---
class LoginIn(BaseModel):
    email: EmailStr
    password: str

class AdminOut(BaseModel):
    admin_id: int
    name: str
    email: EmailStr
    status: AdminStatus
    created_at: datetime

class LoginOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int
    admin: AdminOut

# --- Category ---
class CategoryIn(BaseModel):
    name: str = Field(..., min_length=1)
    slug: SlugStr
    description: str | None = None

class CategoryOut(CategoryIn):
    category_id: int

# --- Template ---
class TemplateIn(BaseModel):
    name: str = Field(..., min_length=1)
    description: str | None = None
    html: str = Field(..., min_length=1)
    css: str

class TemplateOut(TemplateIn):
    template_id: int

# --- Draft ---
class DraftIn(BaseModel):
    title: str = Field(..., min_length=1)
    slug: SlugStr
    meta_description: str = Field(..., min_length=1)
    category_id: int = Field(..., gt=0)
    template_id: int = Field(..., gt=0)
    content_blocks: list[ContentBlock]

class DraftSummaryOut(BaseModel):
    """Omite content_blocks para los listados según convención del contrato."""
    draft_id: int
    title: str
    slug: str
    meta_description: str
    category_id: int
    template_id: int
    created_at: datetime
    updated_at: datetime

class DraftOut(DraftSummaryOut):
    content_blocks: list[ContentBlock]

# --- Publication ---
class PublicationSummaryOut(BaseModel):
    """Omite content_blocks para los listados según convención del contrato."""
    publication_id: int
    title: str
    slug: str
    meta_description: str
    category_id: int
    template_id: int
    status: PublicationStatus
    public_url: str
    published_at: datetime
    archived_at: datetime | None = None

class PublicationOut(PublicationSummaryOut):
    content_blocks: list[ContentBlock]

class PublicationStatusPatchIn(BaseModel):
    status: PublicationStatus