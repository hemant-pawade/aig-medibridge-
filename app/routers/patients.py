import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_db
from app.models.lab_result import LabResult
from app.models.user import User, UserRole
from app.repositories.patient_repo import doctor_has_patient
from app.repositories.report_repo import fetch_patient_visit_summary
from app.schemas.lab import LabResultOut
from app.schemas.patient import (
    PatientCreate,
    PatientOut,
    PatientUpdate,
    PatientVisitSummaryOut,
)
from app.services.patient_service import (
    create_patient_service,
    get_patient_service,
    search_patients_service,
    update_patient_service,
)

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
async def register_patient(
    request: Request,
    payload: PatientCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.RECEPTIONIST))],
) -> PatientOut:
    ip = request.client.host if request.client else "127.0.0.1"
    return await create_patient_service(db, payload, current_user, ip)


@router.get("", response_model=list[PatientOut])
async def search_patients(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTIONIST, UserRole.LAB_TECH
            )
        ),
    ],
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[PatientOut]:
    ip = request.client.host if request.client else "127.0.0.1"
    return await search_patients_service(db, q=q, limit=limit, current_user=current_user, ip=ip)


@router.get("/{patient_id}", response_model=PatientOut)
async def get_patient(
    patient_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTIONIST)),
    ],
) -> PatientOut:
    ip = request.client.host if request.client else "127.0.0.1"
    return await get_patient_service(db, patient_id, current_user, ip)


@router.patch("/{patient_id}", response_model=PatientOut)
async def update_patient(
    patient_id: uuid.UUID,
    payload: PatientUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.RECEPTIONIST))],
) -> PatientOut:
    ip = request.client.host if request.client else "127.0.0.1"
    return await update_patient_service(db, patient_id, payload, current_user, ip)


@router.get("/{patient_id}/visit-summary", response_model=PatientVisitSummaryOut)
async def get_visit_summary(
    patient_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.DOCTOR))],
) -> PatientVisitSummaryOut:
    if current_user.role == UserRole.DOCTOR:
        if not current_user.doctor_id or not await doctor_has_patient(
            db, current_user.doctor_id, patient_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctors can only view visit summaries of their own patients",
            )
    row = await fetch_patient_visit_summary(db, patient_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    return PatientVisitSummaryOut(**row)


@router.get("/{patient_id}/lab-results", response_model=list[LabResultOut])
async def list_patient_lab_results(
    patient_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[
        User, Depends(require_roles(UserRole.ADMIN, UserRole.DOCTOR, UserRole.LAB_TECH))
    ],
) -> list[LabResultOut]:
    res = await db.execute(
        select(LabResult)
        .where(LabResult.patient_id == patient_id)
        .order_by(LabResult.resulted_at.desc())
    )
    return [LabResultOut.model_validate(r) for r in res.scalars().all()]
