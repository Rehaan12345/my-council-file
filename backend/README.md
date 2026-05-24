# MyCIS Backend

FastAPI backend for MyCIS. This service owns the CFMS scraper, PostgreSQL access, watch configuration, polling, and alerts.

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python scripts/init_db.py
uvicorn app.main:app --reload --port 8000
```

## Endpoints

- `GET /api/watch-config`
- `POST /api/watch-config`
- `GET /api/stats`
- `GET /api/files`
- `GET /api/files/{file_number}`
- `GET /api/calendar?month=2026-05`
- `GET|POST /api/poll-cfms`
