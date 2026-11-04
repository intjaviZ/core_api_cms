import asyncpg
from app.repositories.interfaces import ICategoryRepository

class PgCategoryRepository(ICategoryRepository):
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    def _map(self, record: asyncpg.Record | None) -> dict | None:
        return dict(record) if record else None

    async def get_all(self) -> list[dict]:
        query = "SELECT category_id, name, slug, description FROM categories ORDER BY category_id ASC"
        rows = await self.conn.fetch(query)
        return [dict(row) for row in rows]

    async def get_by_id(self, category_id: int) -> dict | None:
        query = "SELECT category_id, name, slug, description FROM categories WHERE category_id = $1"
        row = await self.conn.fetchrow(query, category_id)
        return self._map(row)

    async def get_by_slug(self, slug: str) -> dict | None:
        query = "SELECT category_id, name, slug, description FROM categories WHERE slug = $1"
        row = await self.conn.fetchrow(query, slug)
        return self._map(row)

    async def create(self, data: dict) -> dict:
        query = """
            INSERT INTO categories (name, slug, description)
            VALUES ($1, $2, $3)
            RETURNING category_id, name, slug, description
        """
        row = await self.conn.fetchrow(query, data["name"], data["slug"], data.get("description"))
        return dict(row)

    async def delete(self, category_id: int) -> None:
        query = "DELETE FROM categories WHERE category_id = $1"
        await self.conn.execute(query, category_id)