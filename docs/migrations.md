# Database Schema & Migration Note

## Current Setup (Local SQLite)
- LeadFlow currently initializes tables at FastAPI startup via `Base.metadata.create_all(bind=engine)` in `backend/app/main.py` using SQLAlchemy 2.0 declarative models (`backend/app/models/leadflow.py`).
- SQLite `PRAGMA foreign_keys=ON` is enforced on every DB connection in `backend/app/db/session.py` so `ON DELETE CASCADE` constraints work identically at both the database and ORM levels.
- `DATABASE_URL` is read from `.env` via `pydantic-settings` (`backend/app/core/config.py`), allowing a drop-in switch to PostgreSQL (`postgresql+psycopg://...`).

## Moving to Alembic Migrations
When evolving the schema in production or switching to PostgreSQL:
1. Install Alembic (`pip install alembic`) and run `alembic init alembic` inside `backend/`.
2. Point `target_metadata = Base.metadata` in `alembic/env.py` (importing `app.db.base`).
3. Generate the baseline revision (`alembic revision --autogenerate -m "initial_schema"`) and apply via `alembic upgrade head`.
4. Remove `Base.metadata.create_all(...)` from `lifespan` once Alembic manages all environments.
