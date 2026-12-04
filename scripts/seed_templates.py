import asyncio
import json
import asyncpg

from app.core.database import db_manager

TEMPLATES = [
    {
        "name": "Editorial Clásica",
        "description": "Lectura reposada con tipografía serif, ancho estrecho y acento carmesí.",
        "html": "<!doctype html><html><head><title>{{title}}</title></head><body><header>{{category}}</header><main><h1>{{title}}</h1>{{content}}</main></body></html>",
        "css": "body { font-family: Georgia, serif; max-width: 640px; margin: auto; color: #1f2937; }",
        "config": {
            "regions": ["site_header", "article_header", "content", "site_footer"],
            "theme": {
                "font": "serif",
                "accent": "#9f1239",
                "max_width": "narrow",
            },
        },
    },
    {
        "name": "Técnica / Documentación",
        "description": "Diseño amplio con tipografía monoespaciada para tutoriales y bloques de código.",
        "html": "<!doctype html><html><head><title>{{title}}</title></head><body><header>{{category}}</header><main><h1>{{title}}</h1>{{content}}</main></body></html>",
        "css": "body { font-family: ui-monospace, monospace; max-width: 960px; margin: auto; color: #0f172a; }",
        "config": {
            "regions": ["site_header", "article_header", "content", "site_footer"],
            "theme": {
                "font": "mono",
                "accent": "#0f766e",
                "max_width": "wide",
            },
        },
    },
    {
        "name": "Minimalista Enfocada",
        "description": "Sin cabecera global del sitio; tipografía sans-serif y ancho medio para lectura directa.",
        "html": "<!doctype html><html><head><title>{{title}}</title></head><body><main><h1>{{title}}</h1>{{content}}</main></body></html>",
        "css": "body { font-family: system-ui, sans-serif; max-width: 760px; margin: auto; color: #111827; }",
        "config": {
            "regions": ["article_header", "content", "site_footer"],
            "theme": {
                "font": "sans",
                "accent": "#4f35d2",
                "max_width": "medium",
            },
        },
    },
]


async def seed_templates_with_connection(connection: asyncpg.Connection) -> None:
    for tpl in TEMPLATES:
        config_json = json.dumps(tpl["config"])
        existing_id = await connection.fetchval(
            "SELECT template_id FROM templates WHERE name = $1",
            tpl["name"],
        )

        if existing_id is not None:
            await connection.execute(
                """
                UPDATE templates
                SET description = $1, html = $2, css = $3, config = $4::jsonb
                WHERE template_id = $5
                """,
                tpl["description"],
                tpl["html"],
                tpl["css"],
                config_json,
                existing_id,
            )
            print(f"Plantilla actualizada: '{tpl['name']}' (ID: {existing_id})")
        else:
            template_id = await connection.fetchval(
                """
                INSERT INTO templates (name, description, html, css, config)
                VALUES ($1, $2, $3, $4, $5::jsonb)
                RETURNING template_id
                """,
                tpl["name"],
                tpl["description"],
                tpl["html"],
                tpl["css"],
                config_json,
            )
            print(f"Plantilla creada: '{tpl['name']}' (ID: {template_id})")


async def seed_templates() -> None:
    await db_manager.connect()
    try:
        async with db_manager.pool.acquire() as connection:
            await seed_templates_with_connection(connection)
    finally:
        await db_manager.disconnect()


if __name__ == "__main__":
    asyncio.run(seed_templates())
