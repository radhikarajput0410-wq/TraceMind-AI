# TraceMind incident storage

Run from the repository root with Python 3.11 and Docker Desktop. On a fresh checkout copy .env.example to .env, choose a random hex password, and set POSTGRES_PASSWORD and DATABASE_URL. The URL format is postgresql+asyncpg://tracemind_user:PASSWORD@127.0.0.1:5433/tracemind_db. Keep the credentials used when the volume was initialized. Never commit .env.

    python -m pip install -r backend/requirements-dev.txt
    docker compose up -d --wait postgres
    python -m alembic upgrade head
    python -m scripts.check_database
    python -m pytest --cov=backend.app --cov-fail-under=90
    python -m scripts.smoke_postgres
    python -m uvicorn backend.app.main:app --reload

Open http://127.0.0.1:8000/docs. The API runs on Windows and connects through port 5433. Inside Compose the database address would be postgres:5432. The database volume survives container restarts. Deleting the volume destroys stored data.

## How a request works

FastAPI injects one AsyncSession per request. The service owns write transactions. SQLAlchemy commits on successful exit and rolls back on errors. The repository locks rows before updates and deletes. List queries filter in SQL and sort by creation time and UUID before pagination. Incident responses preserve the previous API contract. Resolved and closed records retain their first resolution timestamp until reopened.

## Tests and migrations

Pytest uses temporary SQLite files independent of .env. The separate smoke command creates a unique synthetic incident in the configured development PostgreSQL database, restarts the app lifespan, reads, updates, filters and deletes that one record. Run it after migrating. Never run the smoke test on production.

For schema changes, import new models in migrations/env.py, generate a revision with python -m alembic revision --autogenerate -m "describe change", inspect the SQL operations and apply with python -m alembic upgrade head. The initial downgrade drops the incidents table and its data. Test downgrades only in a disposable database.
