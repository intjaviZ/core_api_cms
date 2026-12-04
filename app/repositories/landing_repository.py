from datetime import datetime
import json
import asyncpg

from app.repositories.interfaces import ILandingRepository


class PgLandingRepository(ILandingRepository):
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    @staticmethod
    def _decode_json_fields(record: asyncpg.Record | None, fields: tuple[str, ...]) -> dict | None:
        if not record:
            return None
        data = dict(record)
        for field in fields:
            if field in data and isinstance(data[field], str):
                data[field] = json.loads(data[field])
        return data

    _PROFILE_JSON_FIELDS = (
        "hero_segments",
        "about_paragraphs",
        "hero_primary_cta",
        "hero_secondary_cta",
    )

    # --- Profile ---
    async def get_profile(self) -> dict:
        row = await self.conn.fetchrow("SELECT * FROM landing_profile WHERE id = 1")
        if row is None:
            await self.conn.execute(
                """
                INSERT INTO landing_profile (
                    id,
                    hero_name,
                    h1,
                    avatar_image_url,
                    meta_description,
                    hero_segments,
                    hero_primary_cta,
                    hero_secondary_cta,
                    about_paragraphs
                )
                VALUES (
                    1,
                    'Javier Zárate',
                    '',
                    NULL,
                    '',
                    '[]'::jsonb,
                    '{"label":"Proyectos","target_type":"section","target":"#proyectos"}'::jsonb,
                    '{"label":"Github","target_type":"external","target":"https://github.com/intjaviZ"}'::jsonb,
                    '[]'::jsonb
                )
                ON CONFLICT (id) DO NOTHING
                """
            )
            row = await self.conn.fetchrow("SELECT * FROM landing_profile WHERE id = 1")
        return self._decode_json_fields(row, self._PROFILE_JSON_FIELDS)

    async def update_profile(self, data: dict, admin_id: int | None = None) -> dict:
        hero_json = json.dumps(data["hero_segments"])
        primary_cta_json = json.dumps(data["hero_primary_cta"])
        secondary_cta_json = json.dumps(data["hero_secondary_cta"])
        about_json = json.dumps(data["about_paragraphs"])
        query = """
            INSERT INTO landing_profile (
                id,
                hero_name,
                h1,
                avatar_image_url,
                meta_description,
                hero_segments,
                hero_primary_cta,
                hero_secondary_cta,
                about_paragraphs,
                updated_at,
                updated_by
            )
            VALUES (1, $1, $2, $3, $4, $5::jsonb, $6::jsonb, $7::jsonb, $8::jsonb, NOW(), $9)
            ON CONFLICT (id) DO UPDATE
            SET hero_name = EXCLUDED.hero_name,
                h1 = EXCLUDED.h1,
                avatar_image_url = EXCLUDED.avatar_image_url,
                meta_description = EXCLUDED.meta_description,
                hero_segments = EXCLUDED.hero_segments,
                hero_primary_cta = EXCLUDED.hero_primary_cta,
                hero_secondary_cta = EXCLUDED.hero_secondary_cta,
                about_paragraphs = EXCLUDED.about_paragraphs,
                updated_at = NOW(),
                updated_by = EXCLUDED.updated_by
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["hero_name"],
            data["h1"],
            data.get("avatar_image_url"),
            data.get("meta_description", ""),
            hero_json,
            primary_cta_json,
            secondary_cta_json,
            about_json,
            admin_id,
        )
        return self._decode_json_fields(row, self._PROFILE_JSON_FIELDS)

    async def save_publish_metadata(
        self,
        public_url: str,
        checksum_sha256: str,
        published_at: datetime,
        admin_id: int | None = None,
    ) -> dict:
        query = """
            UPDATE landing_profile
            SET public_url = $1,
                checksum_sha256 = $2,
                published_at = $3,
                updated_by = $4
            WHERE id = 1
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            public_url,
            checksum_sha256,
            published_at,
            admin_id,
        )
        return self._decode_json_fields(row, self._PROFILE_JSON_FIELDS)

    # --- Tools ---
    async def list_tools(self) -> list[dict]:
        rows = await self.conn.fetch(
            "SELECT * FROM landing_tools ORDER BY sort_order ASC, tool_id ASC"
        )
        return [dict(r) for r in rows]

    async def get_tool(self, tool_id: int) -> dict | None:
        row = await self.conn.fetchrow(
            "SELECT * FROM landing_tools WHERE tool_id = $1", tool_id
        )
        return dict(row) if row else None

    async def create_tool(self, data: dict) -> dict:
        query = """
            INSERT INTO landing_tools (name, image_url, sort_order)
            VALUES ($1, $2, $3)
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["name"],
            data["image_url"],
            data.get("sort_order", 0),
        )
        return dict(row)

    async def update_tool(self, tool_id: int, data: dict) -> dict | None:
        query = """
            UPDATE landing_tools
            SET name = $1, image_url = $2, sort_order = $3, updated_at = NOW()
            WHERE tool_id = $4
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["name"],
            data["image_url"],
            data.get("sort_order", 0),
            tool_id,
        )
        return dict(row) if row else None

    async def delete_tool(self, tool_id: int) -> bool:
        row = await self.conn.fetchrow(
            "DELETE FROM landing_tools WHERE tool_id = $1 RETURNING tool_id",
            tool_id,
        )
        return row is not None

    async def reorder_tools(self, ids: list[int]) -> list[dict]:
        for sort_order, tool_id in enumerate(ids):
            await self.conn.execute(
                "UPDATE landing_tools SET sort_order = $1, updated_at = NOW() WHERE tool_id = $2",
                sort_order,
                tool_id,
            )
        return await self.list_tools()

    # --- Experiences ---
    async def list_experiences(self) -> list[dict]:
        rows = await self.conn.fetch(
            "SELECT * FROM landing_experiences ORDER BY sort_order ASC, experience_id ASC"
        )
        return [self._decode_json_fields(r, ("technologies",)) for r in rows]

    async def get_experience(self, experience_id: int) -> dict | None:
        row = await self.conn.fetchrow(
            "SELECT * FROM landing_experiences WHERE experience_id = $1",
            experience_id,
        )
        return self._decode_json_fields(row, ("technologies",))

    async def create_experience(self, data: dict) -> dict:
        tech_json = json.dumps(data.get("technologies", []))
        query = """
            INSERT INTO landing_experiences (
                title, project_url, year, description, technologies, sort_order
            )
            VALUES ($1, $2, $3, $4, $5::jsonb, $6)
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["title"],
            data["project_url"],
            data["year"],
            data["description"],
            tech_json,
            data.get("sort_order", 0),
        )
        return self._decode_json_fields(row, ("technologies",))

    async def update_experience(self, experience_id: int, data: dict) -> dict | None:
        tech_json = json.dumps(data.get("technologies", []))
        query = """
            UPDATE landing_experiences
            SET title = $1,
                project_url = $2,
                year = $3,
                description = $4,
                technologies = $5::jsonb,
                sort_order = $6,
                updated_at = NOW()
            WHERE experience_id = $7
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["title"],
            data["project_url"],
            data["year"],
            data["description"],
            tech_json,
            data.get("sort_order", 0),
            experience_id,
        )
        return self._decode_json_fields(row, ("technologies",))

    async def delete_experience(self, experience_id: int) -> bool:
        row = await self.conn.fetchrow(
            "DELETE FROM landing_experiences WHERE experience_id = $1 RETURNING experience_id",
            experience_id,
        )
        return row is not None

    async def reorder_experiences(self, ids: list[int]) -> list[dict]:
        for sort_order, experience_id in enumerate(ids):
            await self.conn.execute(
                "UPDATE landing_experiences SET sort_order = $1, updated_at = NOW() WHERE experience_id = $2",
                sort_order,
                experience_id,
            )
        return await self.list_experiences()

    # --- Presentations ---
    async def list_presentations(self) -> list[dict]:
        rows = await self.conn.fetch(
            "SELECT * FROM landing_presentations ORDER BY sort_order ASC, presentation_id ASC"
        )
        return [dict(r) for r in rows]

    async def get_presentation(self, presentation_id: int) -> dict | None:
        row = await self.conn.fetchrow(
            "SELECT * FROM landing_presentations WHERE presentation_id = $1",
            presentation_id,
        )
        return dict(row) if row else None

    async def create_presentation(self, data: dict) -> dict:
        query = """
            INSERT INTO landing_presentations (
                name, event_type, description, image_url, sort_order
            )
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["name"],
            data["event_type"],
            data["description"],
            data["image_url"],
            data.get("sort_order", 0),
        )
        return dict(row)

    async def update_presentation(self, presentation_id: int, data: dict) -> dict | None:
        query = """
            UPDATE landing_presentations
            SET name = $1,
                event_type = $2,
                description = $3,
                image_url = $4,
                sort_order = $5,
                updated_at = NOW()
            WHERE presentation_id = $6
            RETURNING *
        """
        row = await self.conn.fetchrow(
            query,
            data["name"],
            data["event_type"],
            data["description"],
            data["image_url"],
            data.get("sort_order", 0),
            presentation_id,
        )
        return dict(row) if row else None

    async def delete_presentation(self, presentation_id: int) -> bool:
        row = await self.conn.fetchrow(
            "DELETE FROM landing_presentations WHERE presentation_id = $1 RETURNING presentation_id",
            presentation_id,
        )
        return row is not None

    async def reorder_presentations(self, ids: list[int]) -> list[dict]:
        for sort_order, presentation_id in enumerate(ids):
            await self.conn.execute(
                "UPDATE landing_presentations SET sort_order = $1, updated_at = NOW() WHERE presentation_id = $2",
                sort_order,
                presentation_id,
            )
        return await self.list_presentations()
