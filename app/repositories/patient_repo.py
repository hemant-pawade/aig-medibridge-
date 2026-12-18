import uuid
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.patient import Patient


async def get_patient_by_id(db: AsyncSession, patient_id: uuid.UUID) -> Patient | None:
    res = await db.execute(select(Patient).where(Patient.id == patient_id))
    return res.scalar_one_or_none()


async def get_patient_by_mrn(db: AsyncSession, mrn: str) -> Patient | None:
    res = await db.execute(select(Patient).where(Patient.mrn == mrn))
    return res.scalar_one_or_none()


async def doctor_has_patient(db: AsyncSession, doctor_id: uuid.UUID, patient_id: uuid.UUID) -> bool:
    res = await db.execute(
        select(Appointment.id)
        .where(Appointment.doctor_id == doctor_id, Appointment.patient_id == patient_id)
        .limit(1)
    )
    return res.scalar_one_or_none() is not None


async def search_patients_repo(db: AsyncSession, q: str, limit: int = 20) -> list[Patient]:
    q_clean = q.strip()
    if not q_clean:
        res = await db.execute(select(Patient).order_by(Patient.created_at.desc()).limit(limit))
        return list(res.scalars().all())
    q_lower = q_clean.lower()
    stmt = (
        select(Patient)
        .where(
            or_(
                Patient.mrn.ilike(f"{q_clean}%"),
                func.lower(Patient.last_name + " " + Patient.first_name).op("%")(q_lower),
                func.lower(Patient.first_name + " " + Patient.last_name).like(f"%{q_lower}%"),
                Patient.phone.like(f"%{q_clean}%"),
            )
        )
        .limit(limit)
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())
