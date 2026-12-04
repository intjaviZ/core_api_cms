import os
from typing import AsyncGenerator
import asyncpg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL: str | None = (os.getenv("DATA_BASE") or "").strip() or None


def get_database_url() -> str:
    dsn = (os.getenv("DATA_BASE") or DATABASE_URL or "").strip()
    if not dsn:
        raise RuntimeError(
            "Falta la variable de entorno obligatoria DATA_BASE "
            "(ejemplo: postgresql://user:pass@127.0.0.1:5432/cms_core_db)."
        )
    return dsn


class DatabaseManager:
    def __init__(self):
        self.pool = None

    async def connect(self, dsn: str | None = None):
        target_dsn = (dsn or "").strip() or get_database_url()
        self.pool = await asyncpg.create_pool(
            dsn=target_dsn,
            min_size=2,
            max_size=10,
            command_timeout=60,
            timeout=15,
        )
        print("Conexión a PostgreSQL establecida.")

    async def disconnect(self):
        if self.pool:
            await self.pool.close()
            self.pool = None
            print("Conexión a PostgreSQL cerrada.")


class PgTransactionManager:
    def __init__(self, conn: asyncpg.Connection):
        self._conn = conn

    def transaction(self):
        return self._conn.transaction()


db_manager = DatabaseManager()


async def get_db_connection() -> AsyncGenerator[asyncpg.Connection, None]:
    async with db_manager.pool.acquire() as connection:
        yield connection
