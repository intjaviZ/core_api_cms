# CMS Headless - Core API

API REST para administrar el contenido de un CMS headless. Este MVP está construido con FastAPI y expone operaciones de autenticación, categorías, plantillas, borradores y publicaciones.

> **Estado del proyecto:** los repositorios conectados a las rutas son mocks en memoria. Los cambios se pierden al reiniciar el servidor; la integración con persistencia real está pendiente. No usar como está en producción.

## Funcionalidades

- Inicio de sesión de administrador con tokens JWT.
- Gestión de categorías y plantillas.
- Creación, consulta, actualización y eliminación de borradores.
- Vista previa HTML y publicación de borradores.
- Consulta pública de publicaciones publicadas y categorías.
- Validación de datos y paginación en listados.

## Tecnologías

- Python 3.10 o superior
- FastAPI y Uvicorn
- Pydantic
- PyJWT
- asyncpg (módulo de conexión preparado; la API actualmente usa repositorios mock)

## Instalación y ejecución

Desde la raíz del proyecto, crea y activa un entorno virtual:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
```

Instala las dependencias e inicia el servidor:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

En Linux o macOS, activa el entorno con `source venv/bin/activate`.

La API estará disponible en <http://127.0.0.1:8000>. La documentación interactiva de Swagger UI se encuentra en <http://127.0.0.1:8000/docs> y el esquema OpenAPI en <http://127.0.0.1:8000/openapi.json>.

El modo actual con datos mock no requiere configurar `.env` ni una base de datos.

## Endpoints

Todos los endpoints están versionados bajo `/api/v1`.

| Método | Ruta | Acceso | Descripción |
|---|---|---|---|
| `POST` | `/auth/login` | Público | Inicia sesión y devuelve tokens |
| `POST` | `/categories` | Administrador | Crea una categoría |
| `GET` | `/categories` | Administrador | Lista categorías |
| `DELETE` | `/categories/{categoryId}` | Administrador | Elimina una categoría |
| `POST` | `/templates` | Administrador | Crea una plantilla |
| `GET` | `/templates` | Administrador | Lista plantillas |
| `DELETE` | `/templates/{templateId}` | Administrador | Elimina una plantilla |
| `POST` | `/drafts` | Administrador | Crea un borrador |
| `GET` | `/drafts` | Administrador | Lista borradores; admite `category_id`, `page` y `limit` |
| `GET` | `/drafts/{draftId}` | Administrador | Obtiene un borrador |
| `PUT` | `/drafts/{draftId}` | Administrador | Actualiza un borrador |
| `DELETE` | `/drafts/{draftId}` | Administrador | Elimina un borrador |
| `GET` | `/drafts/{draftId}/preview` | Administrador | Genera una vista previa HTML |
| `POST` | `/drafts/{draftId}/publish` | Administrador | Publica un borrador |
| `GET` | `/publications` | Administrador | Lista publicaciones; admite `status`, `page` y `limit` |
| `GET` | `/publications/{publicationId}` | Administrador | Obtiene una publicación |
| `PATCH` | `/publications/{publicationId}` | Administrador | Cambia el estado de una publicación |
| `GET` | `/public/publications` | Público | Lista publicaciones publicadas; admite `category`, `page` y `limit` |
| `GET` | `/public/publications/{slug}` | Público | Obtiene una publicación por slug |
| `GET` | `/public/categories` | Público | Lista categorías públicas |

Los endpoints protegidos requieren un encabezado `Authorization` con esquema Bearer y el `access_token` devuelto por el inicio de sesión.

Los listados paginados aceptan `page` (desde 1) y `limit` (de 1 a 100). Su respuesta incluye `data` y los metadatos `pagination`.

## Ejemplo de contenido

Los borradores aceptan bloques discriminados por `type`. Por ejemplo:

```json
{
  "type": "paragraph",
  "text": "Contenido del párrafo."
}
```

Los tipos disponibles son `header`, `paragraph`, `quote`, `image` y `list`. Las imágenes deben usar una URL `https`.

## Estructura

```text
app/
├── controllers/   # Coordinación entre rutas y servicios
├── core/          # Seguridad, conexión y manejo de errores
├── repositories/  # Interfaces y repositorios mock
├── routes/        # Endpoints versionados
├── schemas/       # Modelos y validación de datos
└── services/      # Lógica de negocio
```

## Consideraciones

- Los datos de prueba están definidos en los repositorios mock y se reinician al reiniciar el proceso.
- La autenticación y los secretos actuales son de desarrollo. Antes de desplegar, reemplaza las credenciales de prueba, configura secretos seguros y conecta una persistencia adecuada.
- No subas archivos `.env` ni credenciales al repositorio.
