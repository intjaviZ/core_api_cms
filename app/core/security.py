from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets
from dotenv import load_dotenv
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.core.exceptions import AppError

load_dotenv()


def _load_positive_int_env(var_name: str, default: int) -> int:
    raw = (os.getenv(var_name) or "").strip()
    if not raw:
        return default
    try:
        parsed = int(raw)
        return parsed if parsed > 0 else default
    except ValueError:
        return default


# En producción se valida que JWT_SECRET_KEY venga definida y sea segura en load_settings().
# En desarrollo/pruebas sin .env se genera una clave efímera en memoria para evitar secretos hardcodeados.
SECRET_KEY: str = (os.getenv("JWT_SECRET_KEY") or "").strip() or secrets.token_hex(32)
ALGORITHM: str = (os.getenv("JWT_ALGORITHM") or "HS256").strip() or "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES: int = _load_positive_int_env(
    "JWT_ACCESS_TOKEN_EXPIRE_MINUTES", 60
)
REFRESH_TOKEN_EXPIRE_DAYS: int = _load_positive_int_env(
    "JWT_REFRESH_TOKEN_EXPIRE_DAYS", 7
)

security_scheme = HTTPBearer(auto_error=False)


def configure_jwt(
    secret_key: str | None = None,
    algorithm: str = "HS256",
    access_expire_minutes: int = 60,
    refresh_expire_days: int = 7,
) -> None:
    global SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS
    if secret_key:
        SECRET_KEY = secret_key
    ALGORITHM = algorithm
    ACCESS_TOKEN_EXPIRE_MINUTES = access_expire_minutes
    REFRESH_TOKEN_EXPIRE_DAYS = refresh_expire_days


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(plain: str, hashed: str) -> bool:
    return hmac.compare_digest(hash_password(plain), hashed)


def create_tokens(admin_id: int, email: str) -> dict:
    now = datetime.now(timezone.utc)
    access_payload = {
        "sub": str(admin_id),
        "email": email,
        "type": "access",
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    refresh_payload = {
        "sub": str(admin_id),
        "type": "refresh",
        "exp": now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    }
    return {
        "access_token": jwt.encode(access_payload, SECRET_KEY, algorithm=ALGORITHM),
        "refresh_token": jwt.encode(refresh_payload, SECRET_KEY, algorithm=ALGORITHM),
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


def get_current_admin_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> int:
    if not credentials:
        raise AppError(401, "UNAUTHORIZED", "Token Bearer requerido")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            raise AppError(401, "UNAUTHORIZED", "Tipo de token inválido")
        if "role" in payload and str(payload["role"]).strip().lower() != "admin":
            raise AppError(403, "FORBIDDEN", "Se requieren permisos de administrador")
        if payload.get("is_admin") is False:
            raise AppError(403, "FORBIDDEN", "Se requieren permisos de administrador")
        return int(payload["sub"])
    except AppError:
        raise
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise AppError(401, "UNAUTHORIZED", "Token inválido o expirado")
