import argparse
import asyncio
from pathlib import Path
import asyncpg

from app.core.database import get_database_url

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

MIGRATIONS: dict[str, str] = {
    "000": "000_initial_schema",
    "001": "001_builder_integration",
    "002": "002_landing_cms",
    "003": "003_landing_hero_enhancements",
}


async def apply_migration(direction: str, migration: str = "all") -> None:
    if migration == "all":
        keys = list(MIGRATIONS.keys())
        if direction == "down":
            keys = list(reversed(keys))
    else:
        keys = [migration]

    conn = await asyncpg.connect(dsn=get_database_url(), timeout=15)
    try:
        for key in keys:
            sql_path = MIGRATIONS_DIR / f"{MIGRATIONS[key]}_{direction}.sql"
            sql = sql_path.read_text(encoding="utf-8")
            async with conn.transaction():
                await conn.execute(sql)
            print(f"Migración {key} ({direction}) aplicada correctamente desde {sql_path.name}.")
    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Aplica o revierte las migraciones de la base de datos de core_api."
    )
    parser.add_argument(
        "direction",
        choices=["up", "down"],
        help="Dirección de la migración (up o down)",
    )
    parser.add_argument(
        "--migration",
        choices=["all", *MIGRATIONS.keys()],
        default="all",
        help="Migración específica a ejecutar (por defecto: all)",
    )
    args = parser.parse_args()
    asyncio.run(apply_migration(args.direction, args.migration))


if __name__ == "__main__":
    main()
