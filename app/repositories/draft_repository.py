import json
import asyncpg
from app.repositories.interfaces import IDraftRepository


class PgDraftRepository(IDraftRepository):
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    def _map(self, record: asyncpg.Record | None) -> dict | None:
        if not record:
            return None
        d = dict(record)
        if "content_blocks" in d and isinstance(d["content_blocks"], str):
            d["content_blocks"] = json.loads(d["content_blocks"])
        return d

    async def get_all(self, category_id: int | None = None) -> list[dict]:
        if category_id:
            query = "SELECT * FROM drafts WHERE category_id = $1 ORDER BY created_at DESC"
            rows = await self.conn.fetch(query, category_id)
        else:
            query = "SELECT * FROM drafts ORDER BY created_at DESC"
            rows = await self.conn.fetch(query)
        return [self._map(row) for row in rows]

    async def get_by_id(self, draft_id: int) -> dict | None:
        query = "SELECT * FROM drafts WHERE draft_id = $1"
        row = await self.conn.fetchrow(query, draft_id)
        return self._map(row)

    async def get_by_id_for_update(self, draft_id: int) -> dict | None:
        query = "SELECT * FROM drafts WHERE draft_id = $1 FOR UPDATE"
        row = await self.conn.fetchrow(query, draft_id)
        return self._map(row)

    async def get_by_slug(self, slug: str) -> dict | None:
        query = "SELECT * FROM drafts WHERE slug = $1"
        row = await self.conn.fetchrow(query, slug)
        return self._map(row)

    async def create(self, data: dict) -> dict:
        blocks_json = json.dumps(data["content_blocks"])
        query = """
            INSERT INTO drafts (title, slug, meta_description, category_id, template_id, content_blocks)
            VALUES ($1, $2, $3, $4, $5, $6::jsonb)
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["title"],
            data["slug"],
            data["meta_description"],
            data["category_id"],
            data["template_id"],
            blocks_json,
        )
        return self._map(row)

    async def update(self, draft_id: int, data: dict) -> dict:
        blocks_json = json.dumps(data["content_blocks"])
        query = """
            UPDATE drafts
            SET title = $1, slug = $2, meta_description = $3, category_id = $4,
                template_id = $5, content_blocks = $6::jsonb, updated_at = NOW()
            WHERE draft_id = $7
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["title"],
            data["slug"],
            data["meta_description"],
            data["category_id"],
            data["template_id"],
            blocks_json,
            draft_id,
        )
        return self._map(row)

    async def delete(self, draft_id: int) -> None:
        query = "DELETE FROM drafts WHERE draft_id = $1"
        await self.conn.execute(query, draft_id)
