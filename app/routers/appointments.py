import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.appointment import AppointmentCreate, AppointmentOut
from app.services.appointment_service import (
    book_appointment_service,
    cancel_appointment_service,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
async def book_appointment(
    payload: AppointmentCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.RECEPTIONIST))],
) -> AppointmentOut:
    ip = request.client.host if request.client else "127.0.0.1"
    return await book_appointment_service(db, payload, current_user, ip)


@router.delete("/{appointment_id}", response_model=AppointmentOut)
async def cancel_appointment(
    appointment_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.RECEPTIONIST))],
) -> AppointmentOut:
    ip = request.client.host if request.client else "127.0.0.1"
    return await cancel_appointment_service(db, appointment_id, current_user, ip)
