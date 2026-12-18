import uuid
from datetime import date, datetime
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_db
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import Department, Doctor
from app.models.user import User, UserRole
from app.schemas.appointment import AppointmentOut, DoctorOut
from app.services.appointment_service import get_free_slots_service

router = APIRouter(prefix="/doctors", tags=["doctors"])


@router.get("", response_model=list[DoctorOut])
async def list_doctors(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[
        User,
        Depends(
            require_roles(
                UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTIONIST, UserRole.LAB_TECH
            )
        ),
    ],
) -> list[DoctorOut]:
    res = await db.execute(
        select(Doctor, Department.name)
        .join(Department, Department.id == Doctor.department_id)
        .where(Doctor.is_active.is_(True))
        .order_by(Department.name.asc(), Doctor.full_name.asc())
    )
    return [
        DoctorOut(
            id=doc.id,
            full_name=doc.full_name,
            department_id=doc.department_id,
            department_name=dep_name,
            specialization=doc.specialization,
            is_active=doc.is_active,
        )
        for doc, dep_name in res.all()
    ]


@router.get("/{doctor_id}/slots", response_model=list[datetime])
async def get_doctor_free_slots(
    doctor_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[
        User, Depends(require_roles(UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTIONIST))
    ],
    date_str: date = Query(..., alias="date"),
) -> list[datetime]:
    return await get_free_slots_service(db, doctor_id, date_str)


@router.get("/{doctor_id}/appointments", response_model=list[AppointmentOut])
async def get_doctor_schedule(
    doctor_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_roles(UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTIONIST))
    ],
) -> list[AppointmentOut]:
    if current_user.role == UserRole.DOCTOR and current_user.doctor_id != doctor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Doctors can only view their own schedule",
        )
    res = await db.execute(
        select(Appointment)
        .where(
            Appointment.doctor_id == doctor_id,
            Appointment.status == AppointmentStatus.BOOKED,
        )
        .order_by(Appointment.slot_time.asc())
    )
    return [AppointmentOut.model_validate(a) for a in res.scalars().all()]
