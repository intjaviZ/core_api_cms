from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.core.database import db_manager
from fastapi.exceptions import RequestValidationError
from app.core.exceptions import AppError, app_error_handler, validation_error_handler
from app.routes.v1_routes import router as v1_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Se ejecuta al iniciar la API
    await db_manager.connect()
    
    yield # Aquí la API está corriendo y lista para recibir peticiones
    
    # Se ejecuta al apagar la API
    await db_manager.disconnect()
    
app = FastAPI(
    title="CMS Headless - Core API",
    version="1.0.0",
    description="MVP de la API Core (Persistencia y Administración)"
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)

app.include_router(v1_router)