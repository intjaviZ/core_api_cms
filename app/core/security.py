import hashlib
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.core.exceptions import AppError

SECRET_KEY = "cms-headless-secret-key-shared-with-analytics"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7

security_scheme = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def verify_password(plain: str, hashed: str) -> bool:
    return hash_password(plain) == hashed

def create_tokens(admin_id: int, email: str) -> dict:
    now = datetime.now(timezone.utc)
    access_payload = {
        "sub": str(admin_id),
        "email": email,
        "type": "access",
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    }
    refresh_payload = {
        "sub": str(admin_id),
        "type": "refresh",
        "exp": now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    }
    return {
        "access_token": jwt.encode(access_payload, SECRET_KEY, algorithm=ALGORITHM),
        "refresh_token": jwt.encode(refresh_payload, SECRET_KEY, algorithm=ALGORITHM),
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
    }

def get_current_admin_id(
     credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme)
) -> int:
    if not credentials:
        raise AppError(401, "UNAUTHORIZED", "Token Bearer requerido")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            raise AppError(401, "UNAUTHORIZED", "Tipo de token inválido")
        return int(payload["sub"])
    except jwt.PyJWTError:
        raise AppError(401, "UNAUTHORIZED", "Token inválido o expirado")