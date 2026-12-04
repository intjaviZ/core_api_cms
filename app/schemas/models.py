from datetime import datetime
from enum import Enum
import re
from typing import Annotated, Literal, Union
from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator
from pydantic_core import PydanticCustomError

# --- Slugs reservados por builder-sites ---
RESERVED_SLUGS: frozenset[str] = frozenset(
    {"categoria", "api", "assets", "static", "sitemap", "robots", "index", "landing"}
)

HEX_COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"
DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+$")
MAX_DATA_IMAGE_CHARS = 2_800_000  # ~2 MB decodificados

ThemeFont = Literal["sans", "serif", "mono", "humanist", "classic"]
ThemeWidth = Literal["narrow", "medium", "wide"]
TextAlign = Literal["left", "justify", "center"]
ImageShape = Literal["rounded", "square", "framed", "pill"]
QuoteStyle = Literal["line", "card", "editorial"]
CodeStyle = Literal["light", "dark", "bordered"]


def _reject_reserved_slug(value: str) -> str:
    if value in RESERVED_SLUGS:
        raise PydanticCustomError("reserved", "reserved")
    return value


def _is_valid_image_url(value: str) -> bool:
    if value.startswith("https://") and len(value) > len("https://"):
        return True
    if DATA_IMAGE_RE.match(value) and len(value) <= MAX_DATA_IMAGE_CHARS:
        return True
    return False


SlugStr = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]
DraftSlugStr = Annotated[
    str,
    Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80),
    AfterValidator(_reject_reserved_slug),
]


# --- Enumerados ---
class PublicationStatus(str, Enum):
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class AdminStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


# --- Bloque de personalización visual (no-code) ---
class ThemeBlock(BaseModel):
    type: Literal["theme"]
    font: ThemeFont | None = None
    accent: str | None = Field(default=None, pattern=HEX_COLOR_PATTERN)
    secondary_color: str | None = Field(default=None, pattern=HEX_COLOR_PATTERN)
    max_width: ThemeWidth | None = None
    text_align: TextAlign | None = None
    image_shape: ImageShape | None = None
    quote_style: QuoteStyle | None = None
    code_style: CodeStyle | None = None


# --- Bloques de contenido (borradores: permiten texto/código/url vacíos; publicación: estrictos) ---
class DraftHeaderBlock(BaseModel):
    type: Literal["header"]
    text: str = ""
    level: int = Field(default=2, ge=2, le=4)


class DraftParagraphBlock(BaseModel):
    type: Literal["paragraph"]
    text: str = ""


class DraftQuoteBlock(BaseModel):
    type: Literal["quote"]
    text: str = ""


class DraftImageBlock(BaseModel):
    type: Literal["image"]
    url: str = ""
    alt: str = ""

    @field_validator("url")
    @classmethod
    def validate_draft_image_url(cls, v: str) -> str:
        if v == "":
            return v
        if _is_valid_image_url(v):
            return v
        raise PydanticCustomError("invalid_format", "invalid_format")


class DraftCodeBlock(BaseModel):
    type: Literal["code"]
    code: str = ""
    language: str | None = Field(default=None, pattern=r"^[a-z0-9+#-]{1,20}$")


DraftContentBlock = Annotated[
    Union[
        DraftHeaderBlock,
        DraftParagraphBlock,
        DraftQuoteBlock,
        DraftImageBlock,
        DraftCodeBlock,
        ThemeBlock,
    ],
    Field(discriminator="type"),
]


class HeaderBlock(BaseModel):
    type: Literal["header"]
    text: str = Field(..., min_length=1)
    level: int = Field(default=2, ge=2, le=4)


class ParagraphBlock(BaseModel):
    type: Literal["paragraph"]
    text: str = Field(..., min_length=1)


class QuoteBlock(BaseModel):
    type: Literal["quote"]
    text: str = Field(..., min_length=1)


class ImageBlock(BaseModel):
    type: Literal["image"]
    url: str
    alt: str = ""

    @field_validator("url")
    @classmethod
    def validate_image_url(cls, v: str) -> str:
        if _is_valid_image_url(v):
            return v
        raise PydanticCustomError("invalid_format", "invalid_format")


class CodeBlock(BaseModel):
    type: Literal["code"]
    code: str = Field(..., min_length=1)
    language: str | None = Field(default=None, pattern=r"^[a-z0-9+#-]{1,20}$")


ContentBlock = Annotated[
    Union[HeaderBlock, ParagraphBlock, QuoteBlock, ImageBlock, CodeBlock, ThemeBlock],
    Field(discriminator="type"),
]


# --- Paginación ---
class PaginationMeta(BaseModel):
    page: int
    limit: int
    total: int


# --- Auth & Admin ---
class LoginIn(BaseModel):
    email: EmailStr
    password: str


class GoogleLoginIn(BaseModel):
    id_token: str = Field(..., min_length=1)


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
    slug: DraftSlugStr
    meta_description: str = Field(..., min_length=1)
    category_id: int = Field(..., gt=0)
    template_id: int = Field(..., gt=0)
    content_blocks: list[DraftContentBlock]

    @field_validator("content_blocks")
    @classmethod
    def validate_theme_block_position(
        cls, blocks: list[DraftContentBlock]
    ) -> list[DraftContentBlock]:
        theme_indices = [idx for idx, blk in enumerate(blocks) if blk.type == "theme"]
        if len(theme_indices) > 1 or (theme_indices and theme_indices[0] != 0):
            raise PydanticCustomError(
                "invalid_position",
                "El bloque theme solo puede aparecer una vez y en la posición 0",
            )
        return blocks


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
    content_blocks: list[DraftContentBlock]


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
