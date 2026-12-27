import asyncio

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.db.session import database_url
from backend.app.models.incident import Incident


def migrate(connection):
    context.configure(connection=connection, target_metadata=Incident.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run():
    engine = create_async_engine(database_url(), poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


asyncio.run(run())
