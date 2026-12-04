# JAZCREAM CMS - Core API

API REST para administrar el contenido del CMS headless **JAZCREAM** (blog y landing page). Construida con **FastAPI** y **PostgreSQL (`asyncpg`)**, integrada con **builder-sites** (generación estática) y **metrics-api** (GraphQL de analítica).

## Funcionalidades

- Inicio de sesión de administrador con JWT (correo/contraseña y Google Identity Services).
- Gestión de categorías, plantillas no-code (`templates.config`), borradores y publicaciones.
- Gestión y publicación de la Landing Page y sus assets sin Base64.
- Proxy seguro de métricas (blog y landing) hacia `metrics-api` por red interna con `X-API-Key`.
- Vista previa HTML en memoria y publicación transaccional con `builder-sites`.
- Endpoint `GET /health` para monitoreo y reverse proxy.

## Tecnologías

- Python 3.12+ (compatible con Ubuntu Linux y Windows)
- FastAPI y Uvicorn
- Pydantic v2
- PyJWT
- asyncpg (PostgreSQL)
- httpx

## Variables de entorno

Copia `.env.example` a `.env` y completa tus credenciales:

```bash
cp .env.example .env
```

| Variable | Obligatoria | Por defecto | Descripción |
| --- | --- | --- | --- |
| `APP_ENV` | No | `development` | `development`, `staging` o `production` (en `production` exige secretos fuertes y desactiva `/docs` por defecto) |
| `ENABLE_DOCS` | No | `true` en dev / `false` en prod | Habilita o deshabilita `/docs`, `/redoc` y `/openapi.json` |
| `DATA_BASE` | Sí (en prod) | — | Cadena PostgreSQL (`postgresql://user:pass@127.0.0.1:5432/cms_core_db`) |
| `JWT_SECRET_KEY` | Sí (en prod) | Aleatoria efímera en dev | Secreto HS256 de al menos 32 caracteres (`openssl rand -hex 32`) |
| `JWT_ALGORITHM` | No | `HS256` | Algoritmo de firma JWT |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | No | `60` | Vigencia del access token en minutos |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | No | `7` | Vigencia del refresh token en días |
| `CORS_ORIGINS` | Sí (en prod) | `http://localhost:5173` | Orígenes permitidos separados por coma (ej. `https://jazcream-cms.vercel.app`) |
| `PUBLIC_API_BASE_URL` | No | Detectado por request / `X-Forwarded-*` | URL pública HTTPS de la API en producción (`https://api-jazcream.ddns.net`) |
| `PUBLIC_SITE_URL` | No | — | URL pública del sitio estático (`https://jazcream.ddns.net`) |
| `BUILDER_BASE_URL` | Sí | — | URL interna de `builder-sites` sin barra final |
| `BUILDER_TIMEOUT_SECONDS` | No | `10` | Timeout HTTP hacia `builder-sites` |
| `GOOGLE_CLIENT_ID` | No | — | OAuth Client ID de Google Identity Services |
| `METRICS_API_URL` | Sí (si `METRICS_ENABLED=true` en prod) | `http://127.0.0.1:8002/graphql` | Endpoint GraphQL interno de `metrics-api` |
| `METRICS_API_KEY` | Sí (si `METRICS_ENABLED=true` en prod) | — | Clave interna `X-API-Key` compartida con `metrics-api` |
| `METRICS_API_TIMEOUT_SECONDS` | No | `10.0` | Timeout HTTP hacia `metrics-api` |
| `METRICS_ENABLED` | No | `true` | Activa/desactiva las consultas a `metrics-api` |
| `SEED_ADMIN_NAME` | Para seed | — | Nombre del administrador inicial |
| `SEED_ADMIN_EMAIL` | Para seed | — | Correo del administrador inicial (debe coincidir con tu cuenta Google) |
| `SEED_ADMIN_PASSWORD` | Para seed | — | Contraseña del administrador inicial (mínimo 8 caracteres, no subir a Git) |
| `SEED_CATEGORIES` | No | — | Categorías iniciales (`Nombre:slug:Descripción\|...`) |
| `SEED_LANDING_*` | No | — | Datos iniciales opcionales del perfil de la landing |

## Instalación, migraciones y seed

### Linux (Ubuntu 24.04+)

```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Inicializar esquema SQL y seed data

```bash
# 1. Verificar conexión a PostgreSQL
python -m scripts.test_connection

# 2. Crear esquema completo (000 a 003, idempotente)
python -m scripts.run_migration up

# 3. Sembrar admin, plantillas, categorías y perfil base desde .env
python -m scripts.seed_all
```

*(Si necesitas actualizar la contraseña del admin posteriormente: `python -m scripts.seed_admin --update-password`.)*

## Ejecución

### Desarrollo local

```bash
python -m uvicorn app.main:app --reload
```

### Producción (detrás de Nginx con HTTPS)

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips="127.0.0.1"
```

## Resincronización con `builder-sites`

Si `builder-sites` arranca con `dist/` vacío tras un despliegue nuevo:

```bash
python -m scripts.resync_builder --dry-run
python -m scripts.resync_builder
```

## Pruebas

```bash
python -m unittest discover -s tests -v
```
