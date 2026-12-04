from datetime import datetime
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

LANDING_ASSET_FILENAME_RE = re.compile(
    r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,120}\.(png|jpg|jpeg|webp|svg)$"
)
LANDING_RELATIVE_ASSET_RE = re.compile(
    r"^assets/[a-zA-Z0-9][a-zA-Z0-9._-]{0,120}\.(png|jpg|jpeg|webp|svg)$"
)
_MAILTO_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

LANDING_SECTION_TARGETS: frozenset[str] = frozenset(
    {"#inicio", "#sobre-mi", "#herramientas", "#proyectos", "#presentaciones", "#contacto"}
)

DEFAULT_HERO_NAME = "Javier Zárate"
DEFAULT_PRIMARY_CTA: dict[str, str] = {
    "label": "Proyectos",
    "target_type": "section",
    "target": "#proyectos",
}
DEFAULT_SECONDARY_CTA: dict[str, str] = {
    "label": "Github",
    "target_type": "external",
    "target": "https://github.com/intjaviZ",
}

ALLOWED_LANDING_ASSET_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/svg+xml",
    }
)
MAX_LANDING_ASSET_BYTES = 5 * 1024 * 1024  # 5 MB


def is_valid_landing_asset_filename(filename: str) -> bool:
    if not isinstance(filename, str) or ".." in filename:
        return False
    return bool(LANDING_ASSET_FILENAME_RE.match(filename))


def is_valid_https_url(value: str) -> bool:
    if not isinstance(value, str):
        return False
    if not value.startswith("https://") or len(value) <= len("https://"):
        return False
    if any(ch.isspace() for ch in value):
        return False
    return True


def is_valid_mailto_url(value: str) -> bool:
    if not isinstance(value, str):
        return False
    if not value.startswith("mailto:"):
        return False
    if any(ch.isspace() for ch in value):
        return False
    address = value[len("mailto:") :].split("?", 1)[0]
    return bool(_MAILTO_EMAIL_RE.match(address))


def is_valid_landing_image_url(value: str) -> bool:
    if not isinstance(value, str):
        return False
    lowered = value.strip().lower()
    if lowered.startswith(("data:", "http://", "javascript:")):
        return False
    if ".." in value:
        return False
    if LANDING_RELATIVE_ASSET_RE.match(value):
        return True
    return is_valid_https_url(value)


def build_landing_preview_url(
    image_url: str, public_base_url: str | None = None
) -> str:
    if image_url.startswith("assets/"):
        if public_base_url:
            return f"{public_base_url.rstrip('/')}/api/v1/public/landing/{image_url}"
        return f"/api/v1/public/landing/{image_url}"
    return image_url


def _require_non_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("invalid_format", "invalid_format")
    return value


class HeroSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, max_length=500)
    accent: bool = False


class HeroCta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1, max_length=40)
    target_type: Literal["section", "external"]
    target: str = Field(..., min_length=1, max_length=300)

    @field_validator("label")
    @classmethod
    def validate_label(cls, v: str) -> str:
        return _require_non_blank(v)

    @field_validator("target")
    @classmethod
    def validate_target(cls, v: str, info: ValidationInfo) -> str:
        target_type = info.data.get("target_type")
        if target_type == "section":
            if v not in LANDING_SECTION_TARGETS:
                raise PydanticCustomError("invalid_format", "invalid_format")
        elif target_type == "external":
            if not (is_valid_https_url(v) or is_valid_mailto_url(v)):
                raise PydanticCustomError("invalid_format", "invalid_format")
        return v


class LandingProfileUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hero_name: str = Field(..., min_length=1, max_length=100)
    h1: str = Field(..., min_length=1, max_length=140)
    avatar_image_url: str | None = None
    meta_description: str = Field(default="", max_length=320)
    hero_segments: list[HeroSegment] = Field(..., min_length=1)
    hero_primary_cta: HeroCta
    hero_secondary_cta: HeroCta
    about_paragraphs: list[str] = Field(..., min_length=1)

    @field_validator("hero_name", "h1")
    @classmethod
    def validate_non_blank_profile_fields(cls, v: str) -> str:
        return _require_non_blank(v)

    @field_validator("avatar_image_url")
    @classmethod
    def validate_avatar_image_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not isinstance(v, str):
            raise PydanticCustomError("invalid_format", "invalid_format")
        if not v.strip():
            return None
        if not is_valid_landing_image_url(v):
            raise PydanticCustomError("invalid_format", "invalid_format")
        return v

    @field_validator("about_paragraphs")
    @classmethod
    def validate_about_paragraphs(cls, paragraphs: list[str]) -> list[str]:
        cleaned: list[str] = []
        for paragraph in paragraphs:
            if not isinstance(paragraph, str) or not paragraph.strip():
                raise PydanticCustomError("invalid_format", "invalid_format")
            cleaned.append(paragraph)
        return cleaned


class LandingProfileOut(BaseModel):
    hero_name: str
    h1: str
    avatar_image_url: str | None = None
    avatar_preview_url: str | None = None
    meta_description: str
    hero_segments: list[HeroSegment]
    hero_primary_cta: HeroCta
    hero_secondary_cta: HeroCta
    about_paragraphs: list[str]
    public_url: str | None = None
    checksum_sha256: str | None = None
    published_at: datetime | None = None
    updated_at: datetime


class LandingToolIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=80)
    image_url: str
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _require_non_blank(v)

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, v: str) -> str:
        if not is_valid_landing_image_url(v):
            raise PydanticCustomError("invalid_format", "invalid_format")
        return v


class LandingToolOut(BaseModel):
    tool_id: int
    name: str
    image_url: str
    preview_url: str
    sort_order: int


class LandingExperienceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=140)
    project_url: str
    year: str = Field(..., min_length=1, max_length=20)
    description: str = Field(..., min_length=1, max_length=1000)
    technologies: list[str] = Field(default_factory=list)
    sort_order: int = 0

    @field_validator("title", "year", "description")
    @classmethod
    def validate_non_blank_fields(cls, v: str) -> str:
        return _require_non_blank(v)

    @field_validator("project_url")
    @classmethod
    def validate_project_url(cls, v: str) -> str:
        if not is_valid_https_url(v):
            raise PydanticCustomError("invalid_format", "invalid_format")
        return v

    @field_validator("technologies")
    @classmethod
    def validate_technologies(cls, tags: list[str]) -> list[str]:
        cleaned: list[str] = []
        for tag in tags:
            if not isinstance(tag, str):
                raise PydanticCustomError("invalid_format", "invalid_format")
            normalized = tag.strip()
            if not normalized or len(normalized) > 40:
                raise PydanticCustomError("invalid_format", "invalid_format")
            cleaned.append(normalized)
        return cleaned


class LandingExperienceOut(BaseModel):
    experience_id: int
    title: str
    project_url: str
    year: str
    description: str
    technologies: list[str]
    sort_order: int


class LandingPresentationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=140)
    event_type: str = Field(..., min_length=1, max_length=60)
    description: str = Field(..., min_length=1, max_length=1000)
    image_url: str
    sort_order: int = 0

    @field_validator("name", "event_type", "description")
    @classmethod
    def validate_non_blank_fields(cls, v: str) -> str:
        return _require_non_blank(v)

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, v: str) -> str:
        if not is_valid_landing_image_url(v):
            raise PydanticCustomError("invalid_format", "invalid_format")
        return v


class LandingPresentationOut(BaseModel):
    presentation_id: int
    name: str
    event_type: str
    description: str
    image_url: str
    preview_url: str
    sort_order: int


class LandingReorderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(..., min_length=1)

    @field_validator("ids")
    @classmethod
    def validate_ids(cls, ids: list[int]) -> list[int]:
        if any(item_id <= 0 for item_id in ids):
            raise PydanticCustomError("invalid_format", "invalid_format")
        if len(set(ids)) != len(ids):
            raise PydanticCustomError("invalid_format", "invalid_format")
        return ids


class LandingAssetOut(BaseModel):
    filename: str
    relative_url: str
    preview_url: str
    public_url: str
    content_type: str
    size_bytes: int


class LandingFullOut(BaseModel):
    profile: LandingProfileOut
    tools: list[LandingToolOut]
    experiences: list[LandingExperienceOut]
    presentations: list[LandingPresentationOut]


class LandingPublishOut(BaseModel):
    public_url: str
    checksum_sha256: str
    published_at: datetime
    created: bool
