"""Read-only connection and migration check. Never print the connection URL."""
import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.db.session import database_url


async def check():
    engine = create_async_engine(database_url())
    try:
        async with engine.connect() as conn:
            name, user, table = (await conn.execute(text(
                "SELECT current_database(), current_user, to_regclass('public.incidents')::text"
            ))).one()
            print(f"Database {name}, user {user}, incidents table {table or 'missing'}")
            if not table:
                raise SystemExit("Run python -m alembic upgrade head")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(check())
