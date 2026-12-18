import asyncio
import os
import sys
import uuid
from collections.abc import AsyncGenerator
from datetime import date, datetime, timedelta, timezone

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models.doctor import Department, Doctor
from app.models.patient import Patient
from app.models.user import User, UserRole
from app.services.idempotency import flush_idempotency_cache

settings = get_settings()
TEST_ASYNC_URL = settings.TEST_DATABASE_URL
TEST_SYNC_URL = TEST_ASYNC_URL.replace("+asyncpg", "+psycopg2")


@pytest.fixture(scope="session", autouse=True)
def run_test_migrations():
    os.environ["SYNC_DATABASE_URL"] = TEST_SYNC_URL
    os.environ["DATABASE_URL"] = TEST_ASYNC_URL
    get_settings.cache_clear()
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", TEST_SYNC_URL)
    command.upgrade(cfg, "head")
    yield


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(TEST_ASYNC_URL, pool_pre_ping=True)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    # Clean tables before each test (disable audit trigger briefly? No, truncate fails if trigger exists, so delete non-audit + recreate or drop/keep audit)
    sync_eng = create_engine(TEST_SYNC_URL)
    with sync_eng.begin() as conn:
        conn.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_logs_immutable_row;"))
        conn.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_logs_immutable_truncate;"))
        conn.execute(
            text(
                "TRUNCATE TABLE audit_logs, webhook_events, lab_results, appointments, patients, users, doctors, departments RESTART IDENTITY CASCADE;"
            )
        )
        conn.execute(text("ALTER TABLE audit_logs ENABLE TRIGGER trg_audit_logs_immutable_row;"))
        conn.execute(text("ALTER TABLE audit_logs ENABLE TRIGGER trg_audit_logs_immutable_truncate;"))
    sync_eng.dispose()
    await flush_idempotency_cache()

    async with session_maker() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        engine = create_async_engine(TEST_ASYNC_URL, pool_pre_ping=True)
        sm = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
        async with sm() as s:
            yield s
        await engine.dispose()

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seeded_entities(db_session: AsyncSession) -> dict:
    dep = Department(name="Cardiology")
    db_session.add(dep)
    await db_session.flush()

    doc = Doctor(full_name="Dr. Arjun Rao", department_id=dep.id, specialization="Cardiology")
    doc2 = Doctor(full_name="Dr. Meera Nair", department_id=dep.id, specialization="Cardiology")
    db_session.add_all([doc, doc2])
    await db_session.flush()

    pwd = hash_password("TestPass@123")
    admin = User(email="admin@test.demo", full_name="Admin", hashed_password=pwd, role=UserRole.ADMIN)
    doctor = User(
        email="doctor@test.demo",
        full_name="Dr. Arjun Rao",
        hashed_password=pwd,
        role=UserRole.DOCTOR,
        doctor_id=doc.id,
    )
    reception = User(
        email="reception@test.demo",
        full_name="Reception",
        hashed_password=pwd,
        role=UserRole.RECEPTIONIST,
    )
    lab = User(email="lab@test.demo", full_name="Lab Tech", hashed_password=pwd, role=UserRole.LAB_TECH)
    db_session.add_all([admin, doctor, reception, lab])

    pat = Patient(
        mrn="MRN10000001",
        first_name="Aarav",
        last_name="Sharma",
        dob=date(1990, 5, 14),
        gender="M",
        phone="+919876543210",
        email="aarav.sharma@example.com",
        address="Gachibowli, Hyderabad",
    )
    db_session.add(pat)
    await db_session.commit()
    return {
        "department": dep,
        "doctor": doc,
        "doctor2": doc2,
        "patient": pat,
        "users": {"ADMIN": admin, "DOCTOR": doctor, "RECEPTIONIST": reception, "LAB_TECH": lab},
        "password": "TestPass@123",
    }
