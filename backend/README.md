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

## Required environment variables

Minimum required variables:

- `DATABASE_URL`: PostgreSQL connection string for the primary MyCIS database
- `MYCIS_POLL_SECRET`: secret used to protect polling and sync endpoints

Useful defaults are documented in [backend/.env.example](/Users/rehaananjaria/Development/visic/MyCIS/backend/.env.example:1).

## Hosting the backend

The backend is now set up to run as a containerized web service.

### Files added for hosting

- [backend/Dockerfile](/Users/rehaananjaria/Development/visic/MyCIS/backend/Dockerfile:1): production container image
- [backend/scripts/start.sh](/Users/rehaananjaria/Development/visic/MyCIS/backend/scripts/start.sh:1): startup script for hosted environments
- [backend/.dockerignore](/Users/rehaananjaria/Development/visic/MyCIS/backend/.dockerignore:1): keeps the image lean
- [backend/.env.example](/Users/rehaananjaria/Development/visic/MyCIS/backend/.env.example:1): deploy-time env reference

### How startup works

The container starts the API with:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

If you set `MYCIS_INIT_DB_ON_START=true`, startup will run:

```bash
python scripts/init_db.py
```

before launching the API. That is useful for first-time deploys or simple hosts where you do not want a separate migration step.

### Recommended deployment shape

Use any host that can run a Docker container and provide environment variables, for example:

- Render
- Railway
- Fly.io
- Northflank
- AWS App Runner
- a VPS with Docker

Recommended configuration:

- Service type: web service
- Runtime: Docker
- Internal port: `8000`
- Health check path: `/health`

### Required environment variables in production

- `DATABASE_URL`
- `MYCIS_POLL_SECRET`
- `MYCIS_APP_URL`
- `MYCIS_FRONTEND_ORIGINS`

### Optional environment variables

- `MYCIS_WATCHED_DISTRICT`
- `MYCIS_WATCHED_MEMBER`
- `MYCIS_ALERT_EMAILS`
- `MYCIS_POLL_ENABLED`
- `MYCIS_POLL_LOOKBACK_MINUTES`
- `MYCIS_POLL_INTERVAL_MINUTES`
- `MYCIS_RESEND_API_KEY`
- `MYCIS_EMAIL_FROM`
- `MYCIS_TRIAL_DATABASE_URL`
- `BROWSER_USE_API_KEY`
- `MYCIS_INIT_DB_ON_START`

### Example deployment flow

1. Provision a PostgreSQL database.
2. Set `DATABASE_URL` on the host.
3. Set `MYCIS_POLL_SECRET` to a strong random value.
4. Set `MYCIS_APP_URL` to your frontend URL.
5. Set `MYCIS_FRONTEND_ORIGINS` to the allowed frontend origins.
6. For initial bootstrap, either:
   - set `MYCIS_INIT_DB_ON_START=true`, deploy once, then turn it off
   - or run `python scripts/init_db.py` as a one-off job
7. Deploy the backend container.
8. Verify `GET /health`.
9. Verify `GET /api/stats`.

### Build and run locally with Docker

From the `backend` directory:

```bash
docker build -t mycis-backend .
docker run --rm -p 8000:8000 --env-file .env mycis-backend
```

If you want schema initialization during container startup:

```bash
docker run --rm -p 8000:8000 --env-file .env -e MYCIS_INIT_DB_ON_START=true mycis-backend
```

## Endpoints

- `GET /api/watch-config`
- `POST /api/watch-config`
- `GET /api/stats`
- `GET /api/files`
- `GET /api/files/{file_number}`
- `GET /api/calendar?month=2026-05`
- `GET|POST /api/poll-cfms`
