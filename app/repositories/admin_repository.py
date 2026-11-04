import asyncpg
from app.repositories.interfaces import IAdminRepository

class PgAdminRepository(IAdminRepository):
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    def _map(self, record: asyncpg.Record | None) -> dict | None:
        if not record: return None
        return dict(record)

    async def get_by_email(self, email: str) -> dict | None:
        query = "SELECT admin_id, name, email, password as password_hash, status, created_at FROM admins WHERE email = $1"
        row = await self.conn.fetchrow(query, email)
        return self._map(row)

    async def get_by_id(self, admin_id: int) -> dict | None:
        query = "SELECT admin_id, name, email, password as password_hash, status, created_at FROM admins WHERE admin_id = $1"
        row = await self.conn.fetchrow(query, admin_id)
        return self._map(row)