import json
import asyncpg
from app.integrations.builder.snapshot import extract_template_config_from_css
from app.repositories.interfaces import ITemplateRepository


class PgTemplateRepository(ITemplateRepository):
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    def _map(self, record: asyncpg.Record | None) -> dict | None:
        if not record:
            return None
        d = dict(record)
        if "config" in d and isinstance(d["config"], str):
            d["config"] = json.loads(d["config"])
        return d

    async def get_all(self) -> list[dict]:
        query = "SELECT template_id, name, description, html, css FROM templates ORDER BY template_id ASC"
        rows = await self.conn.fetch(query)
        return [dict(row) for row in rows]

    async def get_by_id(self, template_id: int) -> dict | None:
        query = "SELECT template_id, name, description, html, css, config FROM templates WHERE template_id = $1"
        row = await self.conn.fetchrow(query, template_id)
        return self._map(row)

    async def create(self, data: dict) -> dict:
        parsed_config = extract_template_config_from_css(data.get("css"))
        if parsed_config is not None:
            query = """
                INSERT INTO templates (name, description, html, css, config)
                VALUES ($1, $2, $3, $4, $5::jsonb)
                RETURNING template_id, name, description, html, css
            """
            row = await self.conn.fetchrow(
                query,
                data["name"],
                data.get("description"),
                data["html"],
                data["css"],
                json.dumps(parsed_config),
            )
        else:
            query = """
                INSERT INTO templates (name, description, html, css)
                VALUES ($1, $2, $3, $4)
                RETURNING template_id, name, description, html, css
            """
            row = await self.conn.fetchrow(
                query, data["name"], data.get("description"), data["html"], data["css"]
            )
        return dict(row)

    async def delete(self, template_id: int) -> None:
        query = "DELETE FROM templates WHERE template_id = $1"
        await self.conn.execute(query, template_id)
