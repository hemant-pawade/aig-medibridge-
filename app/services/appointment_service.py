import uuid
from datetime import date, datetime, time, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus
from app.models.user import User
from app.repositories.appointment_repo import (
    get_booked_slots_for_day,
    lock_booked_slot,
    lock_doctor_row,
)
from app.repositories.patient_repo import get_patient_by_id
from app.schemas.appointment import AppointmentCreate, AppointmentOut
from app.services.audit_service import record_audit


async def book_appointment_service(
    db: AsyncSession, payload: AppointmentCreate, current_user: User, ip: str
) -> AppointmentOut:
    patient = await get_patient_by_id(db, payload.patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    try:
        doctor = await lock_doctor_row(db, payload.doctor_id)
        if not doctor:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

        existing = await lock_booked_slot(db, payload.doctor_id, payload.slot_time)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Slot {payload.slot_time.isoformat()} is already booked for this doctor",
            )

        appt = Appointment(
            patient_id=payload.patient_id,
            doctor_id=payload.doctor_id,
            slot_time=payload.slot_time,
            status=AppointmentStatus.BOOKED,
            reason=payload.reason,
            created_by=current_user.id,
        )
        db.add(appt)
        await db.flush()
        await record_audit(
            db,
            actor_user_id=current_user.id,
            actor_role=current_user.role.value,
            action="APPOINTMENT_BOOKED",
            resource_type="appointment",
            resource_id=str(appt.id),
            ip=ip,
            details={"doctor_id": str(payload.doctor_id), "slot_time": payload.slot_time.isoformat()},
        )
        await db.commit()
        await db.refresh(appt)
        return AppointmentOut.model_validate(appt)
    except HTTPException:
        await db.rollback()
        raise
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Concurrent conflict: slot {payload.slot_time.isoformat()} already booked",
        )


async def cancel_appointment_service(
    db: AsyncSession, appointment_id: uuid.UUID, current_user: User, ip: str
) -> AppointmentOut:
    res = await db.execute(select(Appointment).where(Appointment.id == appointment_id))
    appt = res.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    appt.status = AppointmentStatus.CANCELLED
    await record_audit(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        action="APPOINTMENT_CANCELLED",
        resource_type="appointment",
        resource_id=str(appt.id),
        ip=ip,
        details={"slot_time": appt.slot_time.isoformat()},
    )
    await db.commit()
    await db.refresh(appt)
    return AppointmentOut.model_validate(appt)


async def get_free_slots_service(
    db: AsyncSession, doctor_id: uuid.UUID, target_date: date
) -> list[datetime]:
    day_start = datetime.combine(target_date, time(9, 0), tzinfo=timezone.utc)
    day_end = datetime.combine(target_date, time(17, 0), tzinfo=timezone.utc)
    booked = await get_booked_slots_for_day(db, doctor_id, day_start, day_end)
    slots: list[datetime] = []
    cur = day_start
    while cur < day_end:
        if cur not in booked:
            slots.append(cur)
        cur += timedelta(minutes=15)
    return slots
