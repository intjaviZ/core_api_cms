import asyncpg
import os
from typing import AsyncGenerator
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATA_BASE")

class DatabaseManager:
    def __init__(self):
        self.pool = None

    async def connect(self):
        self.pool = await asyncpg.create_pool(
            dsn=DATABASE_URL,
            min_size=2,
            max_size=10,
            command_timeout=60,
            timeout=15
        )
        print("Conexión a PostgreSQL establecida.")

    async def disconnect(self):
        if self.pool:
            await self.pool.close()
            print("Conexión a PostgreSQL cerrada.")

db_manager = DatabaseManager()

async def get_db_connection() -> AsyncGenerator[asyncpg.Connection, None]:
    async with db_manager.pool.acquire() as connection:
        yield connection