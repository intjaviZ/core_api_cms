import json
import asyncpg
from app.repositories.interfaces import IPublicationRepository


class PgPublicationRepository(IPublicationRepository):
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    def _map(self, record: asyncpg.Record | None) -> dict | None:
        if not record:
            return None
        d = dict(record)
        if "content_blocks" in d and isinstance(d["content_blocks"], str):
            d["content_blocks"] = json.loads(d["content_blocks"])
        if "frozen_template" in d and isinstance(d["frozen_template"], str):
            d["frozen_template"] = json.loads(d["frozen_template"])
        return d

    async def get_all(self, status: str | None = None, category_id: int | None = None) -> list[dict]:
        conditions = []
        params = []
        idx = 1

        if status:
            conditions.append(f"status = ${idx}")
            params.append(status)
            idx += 1

        if category_id:
            conditions.append(f"category_id = ${idx}")
            params.append(category_id)
            idx += 1

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT * FROM publications {where_clause} ORDER BY published_at DESC"

        rows = await self.conn.fetch(query, *params)
        return [self._map(row) for row in rows]

    async def get_all_ordered_by_id(self) -> list[dict]:
        query = "SELECT * FROM publications ORDER BY publication_id ASC"
        rows = await self.conn.fetch(query)
        return [self._map(row) for row in rows]

    async def get_by_id(self, publication_id: int) -> dict | None:
        query = "SELECT * FROM publications WHERE publication_id = $1"
        row = await self.conn.fetchrow(query, publication_id)
        return self._map(row)

    async def get_by_id_for_update(self, publication_id: int) -> dict | None:
        query = "SELECT * FROM publications WHERE publication_id = $1 FOR UPDATE"
        row = await self.conn.fetchrow(query, publication_id)
        return self._map(row)

    async def get_by_slug(self, slug: str) -> dict | None:
        query = "SELECT * FROM publications WHERE slug = $1"
        row = await self.conn.fetchrow(query, slug)
        return self._map(row)

    async def create(self, data: dict) -> dict:
        blocks_json = json.dumps(data["content_blocks"])
        frozen_template_json = json.dumps(data["frozen_template"])
        query = """
            INSERT INTO publications (
                title, slug, meta_description, category_id, template_id,
                content_blocks, status, public_url, published_at,
                frozen_template, published_by_name
            )
            VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9, $10::jsonb, $11)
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
            data["status"],
            data["public_url"],
            data["published_at"],
            frozen_template_json,
            data.get("published_by_name"),
        )
        return self._map(row)

    async def update_status(self, publication_id: int, status: str, archived_at=None) -> dict:
        query = """
            UPDATE publications
            SET status = $1, archived_at = $2
            WHERE publication_id = $3
            RETURNING *
        """
        row = await self.conn.fetchrow(query, status, archived_at, publication_id)
        return self._map(row)

    async def update_public_url(self, publication_id: int, public_url: str) -> dict:
        query = """
            UPDATE publications
            SET public_url = $1
            WHERE publication_id = $2
            RETURNING *
        """
        row = await self.conn.fetchrow(query, public_url, publication_id)
        return self._map(row)

    async def get_metadata_by_slugs(self, slugs: list[str]) -> list[dict]:
        if not slugs:
            return []
        query = """
            SELECT
                p.publication_id,
                p.slug,
                p.title,
                p.status,
                p.published_at,
                c.category_id,
                c.name AS category_name,
                c.slug AS category_slug
            FROM publications p
            LEFT JOIN categories c ON c.category_id = p.category_id
            WHERE p.slug = ANY($1::text[])
        """
        rows = await self.conn.fetch(query, slugs)
        return [dict(row) for row in rows]
