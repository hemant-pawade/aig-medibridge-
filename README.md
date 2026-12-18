# AIG MediBridge API

Production-style Hospital **HIS / LIS / ERP Integration & OPD Booking System** built with **FastAPI**, **PostgreSQL 16/18**, **SQLAlchemy 2.0 (async)**, **Alembic**, **Redis + Celery**, **PyJWT + RBAC**, and a single-file interactive demo UI at `/`.

> *Interview demo project. Not affiliated with AIG Hospitals. Contains synthetic data only.*

## Architecture
```
[Client / Browser / LIS]
        |
        v
[FastAPI (ASGI, AsyncSession, Pydantic v2, PyJWT + RBAC)]
   |                 |                    |
   v                 v                    v
[PostgreSQL]     [Redis]           [Celery Worker + Beat]
 - Row locks      - Idempotency NX   - ERP/SAP Sync + Backoff
 - Partial UNIQUE - Rate Limit 429   - Nightly Reminders
 - PL/pgSQL + GIN - JWT Blacklist
 - Audit Trigger
```

## Quick Start (Windows PowerShell — Local Python + PostgreSQL)
```powershell
cd C:\Users\hemant\Music\AGI\aig-medibridge
Copy-Item .env.example .env
.\.venv\Scripts\Activate.ps1
alembic upgrade head
python scripts\seed.py
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open: `http://127.0.0.1:8000/` (Interactive Demo UI) and `http://127.0.0.1:8000/docs` (Swagger UI).

## Quick Start (Docker Compose)
```powershell
Copy-Item .env.example .env
docker compose up -d --build
docker compose exec api python scripts/seed.py
docker compose exec api pytest -q
```

## Seeded Demo Credentials (`DEMO_PASSWORD=DemoPass@2026`)
| Role | Email | Password |
|---|---|---|
| ADMIN | `admin@aig.demo` | `DemoPass@2026` |
| DOCTOR | `doctor@aig.demo` | `DemoPass@2026` |
| RECEPTIONIST | `reception@aig.demo` | `DemoPass@2026` |
| LAB_TECH | `lab@aig.demo` | `DemoPass@2026` |

## Run Tests
```powershell
.\.venv\Scripts\pytest.exe -q
```

## Phone Demo on Same Wi-Fi
```powershell
New-NetFirewallRule -DisplayName "AIG MediBridge 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
uvicorn app.main:app --host 0.0.0.0 --port 8000
# Open http://<YOUR-LAPTOP-IP>:8000/ on your phone
```

## Design Decisions
- Used `bcrypt` directly instead of `passlib` (avoids Python 3.12+ passlib deprecation issues).
- Used `PyJWT` (`pyjwt[crypto]`) instead of `python-jose`.
- UTC-normalized 15-minute `CHECK` constraint (`AT TIME ZONE 'UTC'`) so IST (`+05:30`) sessions behave identically.
- Included `fakeredis` (`REDIS_URL=memory://`) and `CELERY_ALWAYS_EAGER=true` for local Windows demos without Docker, while `docker-compose.yml` uses real Redis 7 + Celery workers.
