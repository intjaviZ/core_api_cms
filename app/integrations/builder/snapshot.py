import copy
from datetime import datetime, timezone
import json
import re
from typing import Any

from app.core.config import DEFAULT_TEMPLATE_CONFIG
from app.schemas.landing import DEFAULT_PRIMARY_CTA, DEFAULT_SECONDARY_CTA

_UNSET: Any = object()

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_CMS_CONFIG_COMMENT_RE = re.compile(r"/\*\s*cms-config\s*:\s*(\{.*?\})\s*\*/", re.DOTALL)

_VALID_REGIONS = ("site_header", "article_header", "content", "site_footer")
_VALID_WIDTHS = {"narrow": "640px", "medium": "760px", "wide": "960px"}
_VALID_ALIGNS = {"left", "justify", "center"}

_BUILDER_FONT_MAP = {
    "sans": "sans",
    "serif": "serif",
    "mono": "mono",
    "humanist": "sans",
    "classic": "serif",
}

_FONT_FAMILY_MAP = {
    "sans": 'system-ui, -apple-system, "Segoe UI", sans-serif',
    "serif": 'Georgia, "Times New Roman", serif',
    "humanist": '"Trebuchet MS", "Gill Sans", Verdana, sans-serif',
    "classic": '"Palatino Linotype", "Book Antiqua", Palatino, "Times New Roman", serif',
    "mono": "ui-monospace, Consolas, monospace",
}

_IMAGE_SHAPE_CSS = {
    "rounded": ".article-content img { border-radius: 0.6rem; }",
    "square": ".article-content img { border-radius: 0; }",
    "framed": (
        ".article-content img { border-radius: 0.45rem; padding: 0.45rem; "
        "background: #fff; border: 1px solid #dfe3ec; "
        "box-shadow: 0 2px 10px rgba(29, 36, 51, 0.06); }"
    ),
    "pill": ".article-content img { border-radius: 1.35rem; }",
}

_QUOTE_STYLE_CSS = {
    "line": ".article-content blockquote { padding-left: 1rem; border-left: 3px solid var(--secondary); }",
    "card": (
        ".article-content blockquote { border-left: 0; padding: 1rem 1.25rem; "
        "border-radius: 0.65rem; background: #f6f7fb; border: 1px solid #dfe3ec; }"
    ),
    "editorial": (
        ".article-content blockquote { border-left: 0; border-top: 2px solid var(--secondary); "
        "border-bottom: 1px solid #dfe3ec; padding: 1rem 1.5rem; text-align: center; }"
    ),
}

_CODE_STYLE_CSS = {
    "light": ".article-content pre { background: #f6f7fb; border: 1px solid #dfe3ec; color: #1d2433; }",
    "dark": ".article-content pre { background: #181d29; border: 0; color: #eef1f8; }",
    "bordered": (
        ".article-content pre { background: #ffffff; border: 1px solid #dfe3ec; "
        "border-left: 4px solid var(--accent); color: #1d2433; }"
    ),
}


def split_theme_and_content_blocks(
    content_blocks: list[dict] | None,
) -> tuple[dict | None, list[dict]]:
    """Separa el bloque theme (si existe en índice 0) del resto de bloques de contenido."""
    if not content_blocks:
        return None, []
    theme_block: dict | None = None
    content_only: list[dict] = []
    for idx, blk in enumerate(content_blocks):
        if blk.get("type") == "theme":
            if idx == 0 and theme_block is None:
                theme_block = blk
            continue
        content_only.append(blk)
    return theme_block, content_only


def extract_template_config_from_css(css: str | None) -> dict | None:
    """Extrae una configuración compatible con builder-sites desde /* cms-config:{...} */ en el CSS."""
    if not css:
        return None
    match = _CMS_CONFIG_COMMENT_RE.search(css)
    if not match:
        return None
    try:
        raw = json.loads(match.group(1))
    except ValueError:
        return None
    if not isinstance(raw, dict):
        return None

    result: dict[str, Any] = copy.deepcopy(DEFAULT_TEMPLATE_CONFIG)

    raw_regions = raw.get("regions")
    if isinstance(raw_regions, list):
        filtered = [r for r in raw_regions if r in _VALID_REGIONS]
        if filtered.count("content") == 1:
            result["regions"] = filtered

    theme_src = raw.get("theme") if isinstance(raw.get("theme"), dict) else raw
    font = theme_src.get("font")
    if isinstance(font, str) and font in _BUILDER_FONT_MAP:
        result["theme"]["font"] = _BUILDER_FONT_MAP[font]

    accent = theme_src.get("accent")
    if isinstance(accent, str) and _HEX_COLOR_RE.match(accent):
        result["theme"]["accent"] = accent

    max_width = theme_src.get("max_width")
    if isinstance(max_width, str) and max_width in _VALID_WIDTHS:
        result["theme"]["max_width"] = max_width

    return result


def build_theme_override_css(theme_block: dict | None) -> str:
    """Construye CSS adicional con overrides de ThemeBlock usando únicamente valores validados."""
    if not theme_block or theme_block.get("type") != "theme":
        return ""

    root_vars: list[str] = []

    font = theme_block.get("font")
    if isinstance(font, str) and font in _FONT_FAMILY_MAP:
        root_vars.append(f"  --font: {_FONT_FAMILY_MAP[font]};")

    accent = theme_block.get("accent")
    valid_accent = accent if isinstance(accent, str) and _HEX_COLOR_RE.match(accent) else None
    if valid_accent:
        root_vars.append(f"  --accent: {valid_accent};")

    secondary = theme_block.get("secondary_color")
    valid_secondary = (
        secondary if isinstance(secondary, str) and _HEX_COLOR_RE.match(secondary) else None
    )
    resolved_secondary = valid_secondary or valid_accent
    if resolved_secondary:
        root_vars.append(f"  --secondary: {resolved_secondary};")

    max_width = theme_block.get("max_width")
    if isinstance(max_width, str) and max_width in _VALID_WIDTHS:
        root_vars.append(f"  --max-width: {_VALID_WIDTHS[max_width]};")

    text_align = theme_block.get("text_align")
    if isinstance(text_align, str) and text_align in _VALID_ALIGNS:
        root_vars.append(f"  --text-align: {text_align};")

    rules: list[str] = []
    if root_vars:
        rules.append(":root {\n" + "\n".join(root_vars) + "\n}")
        if text_align in _VALID_ALIGNS:
            rules.append(".article-content { text-align: var(--text-align); }")

    image_shape = theme_block.get("image_shape")
    if isinstance(image_shape, str) and image_shape in _IMAGE_SHAPE_CSS:
        rules.append(_IMAGE_SHAPE_CSS[image_shape])

    quote_style = theme_block.get("quote_style")
    if isinstance(quote_style, str) and quote_style in _QUOTE_STYLE_CSS:
        rules.append(_QUOTE_STYLE_CSS[quote_style])

    code_style = theme_block.get("code_style")
    if isinstance(code_style, str) and code_style in _CODE_STYLE_CSS:
        rules.append(_CODE_STYLE_CSS[code_style])

    return "\n".join(rules)


def inject_theme_css(html: str, theme_block: dict | None) -> str:
    """Inyecta el bloque <style> de ThemeBlock al final de <head> (sin modificar la plantilla)."""
    override_css = build_theme_override_css(theme_block)
    if not override_css:
        return html
    style_tag = f"<style data-cms-theme-override>\n{override_css}\n</style>"
    if "</head>" in html:
        return html.replace("</head>", f"{style_tag}\n</head>", 1)
    return f"{html}\n{style_tag}"


def _format_utc_iso(value: datetime | str) -> str:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        parsed = value

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)

    return parsed.isoformat().replace("+00:00", "Z")


def _sanitize_template(template_config: dict | None) -> dict | None:
    if not template_config:
        return None

    sanitized: dict[str, Any] = {}
    if "regions" in template_config and template_config["regions"] is not None:
        sanitized["regions"] = list(template_config["regions"])

    theme = template_config.get("theme")
    if isinstance(theme, dict):
        sanitized_theme: dict[str, Any] = {}
        font = theme.get("font")
        if isinstance(font, str) and font in _BUILDER_FONT_MAP:
            sanitized_theme["font"] = _BUILDER_FONT_MAP[font]
        accent = theme.get("accent")
        if isinstance(accent, str) and _HEX_COLOR_RE.match(accent):
            sanitized_theme["accent"] = accent
        max_width = theme.get("max_width")
        if isinstance(max_width, str) and max_width in _VALID_WIDTHS:
            sanitized_theme["max_width"] = max_width
        if sanitized_theme:
            sanitized["theme"] = sanitized_theme

    return sanitized or None


def _merge_theme_into_template(
    template_config: dict | None, theme_block: dict | None
) -> dict | None:
    base = _sanitize_template(template_config)
    if not theme_block:
        return base

    overrides: dict[str, Any] = {}
    font = theme_block.get("font")
    if isinstance(font, str) and font in _BUILDER_FONT_MAP:
        overrides["font"] = _BUILDER_FONT_MAP[font]
    accent = theme_block.get("accent")
    if isinstance(accent, str) and _HEX_COLOR_RE.match(accent):
        overrides["accent"] = accent
    max_width = theme_block.get("max_width")
    if isinstance(max_width, str) and max_width in _VALID_WIDTHS:
        overrides["max_width"] = max_width

    if not overrides:
        return base

    merged = copy.deepcopy(base) if base else {}
    theme = dict(merged.get("theme") or {})
    theme.update(overrides)
    merged["theme"] = theme
    return merged


def _sanitize_blocks(content_blocks: list[dict]) -> list[dict]:
    _, content_only = split_theme_and_content_blocks(content_blocks)
    result: list[dict] = []
    for raw in content_only:
        block_type = raw.get("type")
        if block_type == "header":
            level = raw.get("level")
            result.append(
                {
                    "type": "header",
                    "level": 2 if level is None else level,
                    "text": raw.get("text", ""),
                }
            )
        elif block_type == "paragraph":
            result.append(
                {
                    "type": "paragraph",
                    "text": raw.get("text", ""),
                }
            )
        elif block_type == "quote":
            result.append(
                {
                    "type": "quote",
                    "text": raw.get("text", ""),
                }
            )
        elif block_type == "image":
            result.append(
                {
                    "type": "image",
                    "url": raw.get("url", ""),
                    "alt": raw.get("alt", ""),
                }
            )
        elif block_type == "code":
            block: dict[str, Any] = {
                "type": "code",
                "code": raw.get("code", ""),
            }
            if raw.get("language") is not None:
                block["language"] = raw["language"]
            result.append(block)
        else:
            # Preserva el tipo desconocido para que el Builder o la validación lo rechace explícitamente
            result.append({"type": block_type})
    return result


def build_publication_snapshot(
    publication: dict,
    category: dict,
    author_name: str | None = _UNSET,
) -> dict:
    resolved_author = (
        publication.get("published_by_name") if author_name is _UNSET else author_name
    )
    raw_blocks = publication.get("content_blocks") or []
    theme_block, _ = split_theme_and_content_blocks(raw_blocks)

    snapshot: dict[str, Any] = {
        "slug": publication["slug"],
        "title": publication["title"],
        "meta_description": publication.get("meta_description") or "",
        "category": {
            "name": category["name"],
            "slug": category["slug"],
        },
        "published_at": _format_utc_iso(publication["published_at"]),
        "blocks": _sanitize_blocks(raw_blocks),
    }

    if resolved_author:
        snapshot["author"] = resolved_author

    template = _merge_theme_into_template(publication.get("frozen_template"), theme_block)
    if template is not None:
        snapshot["template"] = template

    return snapshot


def build_preview_snapshot(
    draft: dict,
    category: dict,
    template_config: dict | None,
    author_name: str | None = None,
) -> dict:
    raw_blocks = draft.get("content_blocks") or []
    theme_block, _ = split_theme_and_content_blocks(raw_blocks)

    snapshot: dict[str, Any] = {
        "title": draft["title"],
        "meta_description": draft.get("meta_description") or "",
        "category": {
            "name": category["name"],
            "slug": category["slug"],
        },
        "blocks": _sanitize_blocks(raw_blocks),
    }

    if draft.get("slug"):
        snapshot["slug"] = draft["slug"]

    if author_name:
        snapshot["author"] = author_name

    template = _merge_theme_into_template(template_config, theme_block)
    if template is not None:
        snapshot["template"] = template

    return snapshot


def _normalize_cta(raw: Any, default: dict[str, str]) -> dict[str, str]:
    src = raw if isinstance(raw, dict) and raw else default
    return {
        "label": str(src.get("label") or default["label"]),
        "target_type": str(src.get("target_type") or default["target_type"]),
        "target": str(src.get("target") or default["target"]),
    }


def build_landing_snapshot(
    profile: dict,
    tools: list[dict],
    experiences: list[dict],
    presentations: list[dict],
) -> dict:
    """Construye el snapshot exacto esperado por builder-sites para la Landing Page."""
    ordered_tools = sorted(
        tools,
        key=lambda item: (item.get("sort_order", 0), item.get("tool_id", 0)),
    )
    ordered_experiences = sorted(
        experiences,
        key=lambda item: (item.get("sort_order", 0), item.get("experience_id", 0)),
    )
    ordered_presentations = sorted(
        presentations,
        key=lambda item: (item.get("sort_order", 0), item.get("presentation_id", 0)),
    )

    snapshot: dict[str, Any] = {
        "hero_name": str(profile.get("hero_name") or ""),
        "h1": str(profile.get("h1") or ""),
        "avatar_image_url": profile.get("avatar_image_url") or None,
        "meta_description": str(profile.get("meta_description") or ""),
        "hero_segments": [
            {
                "text": str(seg["text"]),
                "accent": bool(seg.get("accent", False)),
            }
            for seg in (profile.get("hero_segments") or [])
        ],
        "hero_primary_cta": _normalize_cta(profile.get("hero_primary_cta"), DEFAULT_PRIMARY_CTA),
        "hero_secondary_cta": _normalize_cta(
            profile.get("hero_secondary_cta"), DEFAULT_SECONDARY_CTA
        ),
        "about_paragraphs": [str(p) for p in (profile.get("about_paragraphs") or [])],
        "tools": [
            {
                "name": str(tool["name"]),
                "image_url": str(tool["image_url"]),
            }
            for tool in ordered_tools
        ],
        "experiences": [
            {
                "title": str(exp["title"]),
                "project_url": str(exp["project_url"]),
                "year": str(exp["year"]),
                "description": str(exp["description"]),
                "technologies": [str(tag) for tag in (exp.get("technologies") or [])],
            }
            for exp in ordered_experiences
        ],
        "presentations": [
            {
                "name": str(pres["name"]),
                "event_type": str(pres["event_type"]),
                "description": str(pres["description"]),
                "image_url": str(pres["image_url"]),
            }
            for pres in ordered_presentations
        ],
    }

    if profile.get("updated_at") is not None:
        snapshot["updated_at"] = _format_utc_iso(profile["updated_at"])

    return snapshot
