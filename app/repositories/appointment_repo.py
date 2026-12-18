import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import Doctor


async def lock_doctor_row(db: AsyncSession, doctor_id: uuid.UUID) -> Doctor | None:
    res = await db.execute(
        select(Doctor).where(Doctor.id == doctor_id, Doctor.is_active.is_(True)).with_for_update()
    )
    return res.scalar_one_or_none()


async def lock_booked_slot(
    db: AsyncSession, doctor_id: uuid.UUID, slot_time: datetime
) -> Appointment | None:
    res = await db.execute(
        select(Appointment)
        .where(
            Appointment.doctor_id == doctor_id,
            Appointment.slot_time == slot_time,
            Appointment.status == AppointmentStatus.BOOKED,
        )
        .with_for_update()
    )
    return res.scalar_one_or_none()


async def get_booked_slots_for_day(
    db: AsyncSession, doctor_id: uuid.UUID, day_start: datetime, day_end: datetime
) -> set[datetime]:
    res = await db.execute(
        select(Appointment.slot_time).where(
            Appointment.doctor_id == doctor_id,
            Appointment.status == AppointmentStatus.BOOKED,
            Appointment.slot_time >= day_start,
            Appointment.slot_time < day_end,
        )
    )
    return set(res.scalars().all())
