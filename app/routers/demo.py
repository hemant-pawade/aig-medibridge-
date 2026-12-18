import uuid
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import require_roles
from app.db.session import get_db
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.lab_result import LabResult
from app.models.patient import Patient
from app.models.user import User, UserRole
from app.services.idempotency import set_erp_fail_rate

router = APIRouter(prefix="/demo", tags=["demo"])


class ResetSlotRequest(BaseModel):
    doctor_id: uuid.UUID
    slot_time: datetime


class ErpFailRateRequest(BaseModel):
    fail_rate: float = Field(..., ge=0.0, le=1.0)


@router.get("/stats")
async def demo_stats(db: Annotated[AsyncSession, Depends(get_db)]) -> dict:
    patients = (await db.execute(select(func.count(Patient.id)))).scalar_one()
    appointments = (await db.execute(select(func.count(Appointment.id)))).scalar_one()
    lab_results = (await db.execute(select(func.count(LabResult.id)))).scalar_one()
    audit_logs = (await db.execute(select(func.count(AuditLog.id)))).scalar_one()
    return {
        "patients": patients,
        "appointments": appointments,
        "lab_results": lab_results,
        "audit_logs": audit_logs,
    }


@router.get("/credentials")
async def demo_credentials() -> list[dict]:
    settings = get_settings()
    return [
        {"role": "ADMIN", "email": "admin@aig.demo", "password": settings.DEMO_PASSWORD},
        {"role": "DOCTOR", "email": "doctor@aig.demo", "password": settings.DEMO_PASSWORD},
        {"role": "RECEPTIONIST", "email": "reception@aig.demo", "password": settings.DEMO_PASSWORD},
        {"role": "LAB_TECH", "email": "lab@aig.demo", "password": settings.DEMO_PASSWORD},
    ]


@router.post("/reset-slot")
async def reset_slot(
    payload: ResetSlotRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
) -> dict:
    res = await db.execute(
        delete(Appointment).where(
            Appointment.doctor_id == payload.doctor_id,
            Appointment.slot_time == payload.slot_time,
            Appointment.status == AppointmentStatus.BOOKED,
        )
    )
    await db.commit()
    return {"deleted": res.rowcount or 0}


@router.post("/erp-fail-rate")
async def set_demo_erp_fail_rate(
    payload: ErpFailRateRequest,
    _: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
) -> dict:
    await set_erp_fail_rate(payload.fail_rate)
    return {"fail_rate": payload.fail_rate}


@router.post("/try-tamper-audit")
async def try_tamper_audit(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
) -> dict:
    try:
        await db.execute(text("DELETE FROM audit_logs WHERE id = (SELECT MIN(id) FROM audit_logs)"))
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        return {
            "blocked": True,
            "error": str(exc.orig).splitlines()[0],
            "message": "audit_logs is append-only (blocked by PostgreSQL trigger)",
        }
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Unexpected mutation")
