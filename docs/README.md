# LeadFlow Documentation

LeadFlow is a local, single-user LinkedIn lead extraction and Excel management tool.

## Architecture Overview
- `frontend/`: Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui-style components, `lucide-react`
- `backend/`: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite, `openpyxl`
- Layers: `api -> services -> (providers, extraction, repositories)`
