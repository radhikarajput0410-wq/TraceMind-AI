from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.core.config import settings


def database_url() -> str:
    secret = settings.DATABASE_URL
    if not secret or not secret.get_secret_value().strip():
        raise RuntimeError("Set DATABASE_URL in the project .env file")
    return secret.get_secret_value()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One pool per application process. Sessions belong to individual requests.
    engine = create_async_engine(database_url(), pool_pre_ping=True, hide_parameters=True)
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield
    finally:
        await engine.dispose()


async def get_db(request: Request):
    async with request.app.state.sessions() as session:
        yield session  # Closing rolls back any uncommitted transaction.
