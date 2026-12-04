import argparse
import asyncio
import os
import sys
from typing import Mapping
import asyncpg
from dotenv import load_dotenv

from app.core.database import db_manager
from app.core.security import hash_password

load_dotenv()


def load_admin_seed_config(env: Mapping[str, str] | None = None) -> tuple[str, str, str]:
    source = os.environ if env is None else env

    name = (source.get("SEED_ADMIN_NAME") or "").strip()
    email = (source.get("SEED_ADMIN_EMAIL") or "").strip().lower()
    password = (source.get("SEED_ADMIN_PASSWORD") or "").strip()

    if not name:
        raise ValueError("Falta la variable de entorno SEED_ADMIN_NAME en .env.")
    if not email or "@" not in email:
        raise ValueError("Falta una dirección válida en SEED_ADMIN_EMAIL en .env.")
    if not password:
        raise ValueError(
            "Falta la variable de entorno SEED_ADMIN_PASSWORD en .env. "
            "Define tu contraseña antes de ejecutar el seed."
        )
    if len(password) < 8 or password.lower().startswith("change-me"):
        raise ValueError(
            "SEED_ADMIN_PASSWORD debe tener al menos 8 caracteres y no usar un valor de ejemplo."
        )

    return name, email, password


async def seed_admin_with_connection(
    connection: asyncpg.Connection,
    *,
    env: Mapping[str, str] | None = None,
    update_password: bool = False,
) -> int | None:
    name, email, password = load_admin_seed_config(env)
    password_hash = hash_password(password)

    if update_password:
        admin_id = await connection.fetchval(
            """
            INSERT INTO admins (name, email, password, status)
            VALUES ($1, $2, $3, 'ACTIVE')
            ON CONFLICT (email) DO UPDATE
            SET name = EXCLUDED.name,
                password = EXCLUDED.password,
                status = 'ACTIVE'
            RETURNING admin_id;
            """,
            name,
            email,
            password_hash,
        )
        print(f"Administrador creado o actualizado ({email}). ID: {admin_id}")
        return admin_id

    admin_id = await connection.fetchval(
        """
        INSERT INTO admins (name, email, password, status)
        VALUES ($1, $2, $3, 'ACTIVE')
        ON CONFLICT (email) DO NOTHING
        RETURNING admin_id;
        """,
        name,
        email,
        password_hash,
    )

    if admin_id:
        print(f"Administrador creado ({email}). ID: {admin_id}")
    else:
        print(f"El administrador ({email}) ya existe. No se realizaron cambios.")
    return admin_id


async def create_admin(update_password: bool = False) -> None:
    await db_manager.connect()
    try:
        async with db_manager.pool.acquire() as connection:
            await seed_admin_with_connection(connection, update_password=update_password)
    finally:
        await db_manager.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crea el administrador inicial tomando SEED_ADMIN_* desde .env."
    )
    parser.add_argument(
        "--update-password",
        action="store_true",
        help="Si el correo ya existe, actualiza también el nombre, estado ACTIVE y contraseña.",
    )
    args = parser.parse_args()
    try:
        asyncio.run(create_admin(update_password=args.update_password))
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
