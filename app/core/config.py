from dataclasses import dataclass
import os
from typing import Mapping
from dotenv import load_dotenv

load_dotenv()

DEFAULT_TEMPLATE_CONFIG: dict = {
    "regions": ["site_header", "article_header", "content", "site_footer"],
    "theme": {
        "font": "sans",
        "accent": "#4f35d2",
        "max_width": "medium",
    },
}

DEFAULT_DEV_CORS_ORIGINS: tuple[str, ...] = ("http://localhost:5173",)
_VALID_ENV_ALIASES: dict[str, str] = {
    "development": "development",
    "dev": "development",
    "local": "development",
    "staging": "staging",
    "production": "production",
    "prod": "production",
    "test": "test",
}


class ConfigurationError(RuntimeError):
    """Error lanzado cuando falta o es inválida una variable de entorno obligatoria."""


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    builder_base_url: str
    builder_timeout_seconds: float = 10.0
    google_client_id: str | None = None
    metrics_api_url: str = "http://127.0.0.1:8002/graphql"
    metrics_api_key: str | None = None
    metrics_api_timeout_seconds: float = 10.0
    metrics_enabled: bool = True
    app_env: str = "development"
    cors_origins: tuple[str, ...] = DEFAULT_DEV_CORS_ORIGINS
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 7
    public_api_base_url: str | None = None
    public_site_url: str | None = None
    enable_docs: bool = True


def _parse_bool(raw_value: str, var_name: str) -> bool:
    normalized = raw_value.strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    raise ConfigurationError(
        f"{var_name} debe ser un booleano válido (true/false); se recibió '{raw_value}'."
    )


def _parse_positive_float(raw_value: str, var_name: str) -> float:
    try:
        parsed = float(raw_value)
    except ValueError as exc:
        raise ConfigurationError(
            f"{var_name} debe ser un número positivo; se recibió '{raw_value}'."
        ) from exc

    if parsed <= 0:
        raise ConfigurationError(
            f"{var_name} debe ser mayor que 0; se recibió '{raw_value}'."
        )
    return parsed


def _parse_positive_int(raw_value: str, var_name: str) -> int:
    try:
        parsed = int(raw_value)
    except ValueError as exc:
        raise ConfigurationError(
            f"{var_name} debe ser un entero positivo; se recibió '{raw_value}'."
        ) from exc

    if parsed <= 0:
        raise ConfigurationError(
            f"{var_name} debe ser mayor que 0; se recibió '{raw_value}'."
        )
    return parsed


def _parse_app_env(raw_value: str) -> str:
    normalized = raw_value.strip().lower()
    if normalized in _VALID_ENV_ALIASES:
        return _VALID_ENV_ALIASES[normalized]
    raise ConfigurationError(
        f"APP_ENV inválido ('{raw_value}'). Valores permitidos: development, staging, production, test."
    )


def _parse_optional_http_url(raw_value: str | None, var_name: str) -> str | None:
    cleaned = (raw_value or "").strip().rstrip("/")
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        raise ConfigurationError(
            f"{var_name} debe iniciar con http:// o https://; se recibió '{raw_value}'."
        )
    return cleaned


def _parse_cors_origins(raw_value: str | None) -> tuple[str, ...]:
    if not raw_value:
        return ()
    seen: list[str] = []
    for item in raw_value.split(","):
        origin = item.strip().rstrip("/")
        if origin and origin not in seen:
            seen.append(origin)
    return tuple(seen)


def get_app_env(env: Mapping[str, str] | None = None) -> str:
    source = os.environ if env is None else env
    raw_env = (source.get("APP_ENV") or "development").strip()
    return _parse_app_env(raw_env)


def get_cors_origins(env: Mapping[str, str] | None = None) -> list[str]:
    source = os.environ if env is None else env
    parsed = _parse_cors_origins(source.get("CORS_ORIGINS"))
    if parsed:
        return list(parsed)
    if get_app_env(source) == "production":
        return []
    return list(DEFAULT_DEV_CORS_ORIGINS)


def get_enable_docs(env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    raw_docs = (source.get("ENABLE_DOCS") or "").strip()
    if raw_docs:
        return _parse_bool(raw_docs, "ENABLE_DOCS")
    return get_app_env(source) != "production"


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env

    app_env = get_app_env(source)
    is_production = app_env == "production"

    raw_base_url = (source.get("BUILDER_BASE_URL") or "").strip()
    if not raw_base_url:
        raise ConfigurationError(
            "Falta la variable de entorno obligatoria BUILDER_BASE_URL "
            "(ejemplo: http://127.0.0.1:8001)."
        )
    builder_base_url = raw_base_url.rstrip("/")

    raw_timeout = (source.get("BUILDER_TIMEOUT_SECONDS") or "10").strip()
    builder_timeout_seconds = _parse_positive_float(raw_timeout, "BUILDER_TIMEOUT_SECONDS")

    database_url = (source.get("DATA_BASE") or "").strip() or None
    if is_production and not database_url:
        raise ConfigurationError(
            "Falta la variable de entorno obligatoria DATA_BASE en modo production."
        )

    google_client_id = (source.get("GOOGLE_CLIENT_ID") or "").strip() or None

    raw_metrics_enabled = (source.get("METRICS_ENABLED") or "true").strip()
    metrics_enabled = _parse_bool(raw_metrics_enabled, "METRICS_ENABLED")

    if "METRICS_API_URL" in source:
        metrics_api_url = (source.get("METRICS_API_URL") or "").strip()
        if metrics_enabled and not metrics_api_url:
            raise ConfigurationError(
                "METRICS_API_URL no puede estar vacía cuando METRICS_ENABLED=true "
                "(ejemplo: http://127.0.0.1:8002/graphql)."
            )
    elif is_production and metrics_enabled:
        raise ConfigurationError(
            "Falta la variable de entorno obligatoria METRICS_API_URL en modo production."
        )
    else:
        metrics_api_url = "http://127.0.0.1:8002/graphql"

    metrics_api_key = (source.get("METRICS_API_KEY") or "").strip() or None
    if is_production and metrics_enabled and not metrics_api_key:
        raise ConfigurationError(
            "Falta la variable de entorno obligatoria METRICS_API_KEY en modo production."
        )

    raw_metrics_timeout = (source.get("METRICS_API_TIMEOUT_SECONDS") or "10.0").strip()
    metrics_api_timeout_seconds = _parse_positive_float(
        raw_metrics_timeout, "METRICS_API_TIMEOUT_SECONDS"
    )

    cors_origins = _parse_cors_origins(source.get("CORS_ORIGINS"))
    if not cors_origins:
        if is_production:
            raise ConfigurationError(
                "Falta la variable de entorno obligatoria CORS_ORIGINS en modo production "
                "(ejemplo: https://tu-cms.vercel.app)."
            )
        cors_origins = DEFAULT_DEV_CORS_ORIGINS

    jwt_secret_key = (source.get("JWT_SECRET_KEY") or "").strip() or None
    if is_production:
        if not jwt_secret_key or len(jwt_secret_key) < 32 or jwt_secret_key.lower().startswith("change-me"):
            raise ConfigurationError(
                "JWT_SECRET_KEY es obligatoria en production y debe tener al menos 32 caracteres seguros."
            )

    jwt_algorithm = (source.get("JWT_ALGORITHM") or "HS256").strip() or "HS256"
    jwt_access_token_expire_minutes = _parse_positive_int(
        (source.get("JWT_ACCESS_TOKEN_EXPIRE_MINUTES") or "60").strip(),
        "JWT_ACCESS_TOKEN_EXPIRE_MINUTES",
    )
    jwt_refresh_token_expire_days = _parse_positive_int(
        (source.get("JWT_REFRESH_TOKEN_EXPIRE_DAYS") or "7").strip(),
        "JWT_REFRESH_TOKEN_EXPIRE_DAYS",
    )

    public_api_base_url = _parse_optional_http_url(
        source.get("PUBLIC_API_BASE_URL"), "PUBLIC_API_BASE_URL"
    )
    public_site_url = _parse_optional_http_url(
        source.get("PUBLIC_SITE_URL"), "PUBLIC_SITE_URL"
    )
    enable_docs = get_enable_docs(source)

    return Settings(
        database_url=database_url,
        builder_base_url=builder_base_url,
        builder_timeout_seconds=builder_timeout_seconds,
        google_client_id=google_client_id,
        metrics_api_url=metrics_api_url,
        metrics_api_key=metrics_api_key,
        metrics_api_timeout_seconds=metrics_api_timeout_seconds,
        metrics_enabled=metrics_enabled,
        app_env=app_env,
        cors_origins=cors_origins,
        jwt_secret_key=jwt_secret_key,
        jwt_algorithm=jwt_algorithm,
        jwt_access_token_expire_minutes=jwt_access_token_expire_minutes,
        jwt_refresh_token_expire_days=jwt_refresh_token_expire_days,
        public_api_base_url=public_api_base_url,
        public_site_url=public_site_url,
        enable_docs=enable_docs,
    )
