import argparse
import asyncio
import json
import os
import re
import sys
from typing import Mapping
import asyncpg
from dotenv import load_dotenv

from app.core.database import db_manager
from scripts.seed_admin import seed_admin_with_connection
from scripts.seed_templates import seed_templates_with_connection

load_dotenv()

_SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def parse_seed_categories(raw_value: str | None) -> list[dict[str, str | None]]:
    """
    Parsea SEED_CATEGORIES desde .env con formato:
      Nombre:slug:Descripción|Nombre 2:slug-2:Descripción 2
    La descripción es opcional.
    """
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return []

    categories: list[dict[str, str | None]] = []
    for entry in cleaned.split("|"):
        entry = entry.strip()
        if not entry:
            continue
        parts = [part.strip() for part in entry.split(":", maxsplit=2)]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            raise ValueError(
                f"Entrada inválida en SEED_CATEGORIES: '{entry}'. "
                "Formato esperado: 'Nombre:slug:Descripción opcional'."
            )
        name, slug = parts[0], parts[1].lower()
        description = parts[2] if len(parts) == 3 and parts[2] else None
        if not _SLUG_RE.match(slug):
            raise ValueError(
                f"Slug inválido en SEED_CATEGORIES ('{slug}'). "
                "Usa solo minúsculas, números y guiones medios."
            )
        categories.append({"name": name, "slug": slug, "description": description})
    return categories


async def seed_categories_with_connection(
    connection: asyncpg.Connection,
    env: Mapping[str, str] | None = None,
) -> None:
    source = os.environ if env is None else env
    categories = parse_seed_categories(source.get("SEED_CATEGORIES"))
    if not categories:
        print("SEED_CATEGORIES no definido o vacío: se omite la siembra de categorías.")
        return

    for cat in categories:
        category_id = await connection.fetchval(
            """
            INSERT INTO categories (name, slug, description)
            VALUES ($1, $2, $3)
            ON CONFLICT (slug) DO NOTHING
            RETURNING category_id;
            """,
            cat["name"],
            cat["slug"],
            cat["description"],
        )
        if category_id:
            print(f"Categoría creada: '{cat['name']}' (slug={cat['slug']}, ID={category_id})")
        else:
            print(f"Categoría ya existente: '{cat['slug']}'. Sin cambios.")


async def seed_landing_profile_with_connection(
    connection: asyncpg.Connection,
    env: Mapping[str, str] | None = None,
) -> None:
    source = os.environ if env is None else env

    hero_name = (source.get("SEED_LANDING_HERO_NAME") or "").strip()
    h1 = (source.get("SEED_LANDING_H1") or "").strip()
    meta_description = (source.get("SEED_LANDING_META_DESCRIPTION") or "").strip()
    github_url = (source.get("SEED_LANDING_GITHUB_URL") or "").strip()

    if not any([hero_name, h1, meta_description, github_url]):
        print("Variables SEED_LANDING_* no definidas: se conserva el perfil base de la landing.")
        return

    existing = await connection.fetchrow(
        "SELECT h1, meta_description FROM landing_profile WHERE id = 1"
    )

    primary_cta = json.dumps(
        {"label": "Proyectos", "target_type": "section", "target": "#proyectos"}
    )
    secondary_cta = (
        json.dumps({"label": "Github", "target_type": "external", "target": github_url})
        if github_url.startswith("https://")
        else None
    )

    if existing is None:
        await connection.execute(
            """
            INSERT INTO landing_profile (
                id,
                hero_name,
                h1,
                meta_description,
                hero_segments,
                hero_primary_cta,
                hero_secondary_cta,
                about_paragraphs
            )
            VALUES (
                1,
                $1,
                $2,
                $3,
                '[]'::jsonb,
                $4::jsonb,
                COALESCE($5::jsonb, '{"label":"Github","target_type":"external","target":"https://github.com/intjaviZ"}'::jsonb),
                '[]'::jsonb
            )
            ON CONFLICT (id) DO NOTHING;
            """,
            hero_name or "Javier Zárate",
            h1,
            meta_description,
            primary_cta,
            secondary_cta,
        )
        print("Perfil inicial de la landing creado desde .env.")
        return

    # Solo rellena si todavía está vacío (sin sobreescribir edición hecha en el CMS)
    if not (existing["h1"] or "").strip() and h1:
        await connection.execute(
            """
            UPDATE landing_profile
            SET hero_name = CASE WHEN $1 <> '' THEN $1 ELSE hero_name END,
                h1 = $2,
                meta_description = CASE WHEN $3 <> '' THEN $3 ELSE meta_description END,
                hero_secondary_cta = COALESCE($4::jsonb, hero_secondary_cta),
                updated_at = NOW()
            WHERE id = 1;
            """,
            hero_name,
            h1,
            meta_description,
            secondary_cta,
        )
        print("Perfil inicial de la landing completado desde .env.")
    else:
        print("Perfil de la landing ya contiene datos. No se realizaron cambios.")


async def run_all_seeds(update_password: bool = False) -> None:
    await db_manager.connect()
    try:
        async with db_manager.pool.acquire() as connection:
            await seed_admin_with_connection(connection, update_password=update_password)
            await seed_templates_with_connection(connection)
            await seed_categories_with_connection(connection)
            await seed_landing_profile_with_connection(connection)
    finally:
        await db_manager.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta la siembra completa e idempotente de JAZCREAM Core API "
            "(admin, plantillas, categorías y perfil base de landing desde .env)."
        )
    )
    parser.add_argument(
        "--update-password",
        action="store_true",
        help="Actualiza la contraseña del administrador si ya existe.",
    )
    args = parser.parse_args()
    try:
        asyncio.run(run_all_seeds(update_password=args.update_password))
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
