import asyncio
import asyncpg

from app.core.database import get_database_url


async def test_connection() -> None:
    connection = None

    try:
        connection = await asyncpg.connect(
            dsn=get_database_url(),
            timeout=15,
        )

        result = await connection.fetchval("SELECT version()")
        print("Conexión exitosa:")
        print(result)

    except Exception as exc:
        print(f"Error de conexión: {type(exc).__name__}")
        print(str(exc))
        raise SystemExit(1) from exc

    finally:
        if connection:
            await connection.close()


if __name__ == "__main__":
    asyncio.run(test_connection())
