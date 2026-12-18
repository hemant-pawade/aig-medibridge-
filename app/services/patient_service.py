import uuid
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pii import mask_dob, mask_email, mask_mrn, mask_name, mask_phone
from app.models.patient import Patient
from app.models.user import User, UserRole
from app.repositories.patient_repo import (
    doctor_has_patient,
    get_patient_by_id,
    search_patients_repo,
)
from app.schemas.patient import PatientCreate, PatientOut, PatientUpdate
from app.services.audit_service import record_audit


def serialize_patient_for_role(patient: Patient, role: UserRole) -> PatientOut:
    if role == UserRole.LAB_TECH:
        return PatientOut(
            id=patient.id,
            mrn=patient.mrn,
            first_name=patient.first_name,
            last_name=patient.last_name,
        )
    if role == UserRole.RECEPTIONIST:
        return PatientOut(
            id=patient.id,
            mrn=patient.mrn,
            first_name=patient.first_name,
            last_name=patient.last_name,
            dob=mask_dob(patient.dob),
            gender=patient.gender,
            phone=mask_phone(patient.phone),
            email=mask_email(patient.email),
            address=None,
            created_at=patient.created_at,
        )
    return PatientOut.model_validate(patient)


async def create_patient_service(
    db: AsyncSession, payload: PatientCreate, current_user: User, ip: str
) -> PatientOut:
    patient = Patient(**payload.model_dump())
    db.add(patient)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        action="PATIENT_CREATE",
        resource_type="patient",
        resource_id=str(patient.id),
        ip=ip,
        details={"mrn": patient.mrn, "name": f"{patient.first_name} {patient.last_name}"},
    )
    await db.commit()
    await db.refresh(patient)
    return serialize_patient_for_role(patient, current_user.role)


async def get_patient_service(
    db: AsyncSession, patient_id: uuid.UUID, current_user: User, ip: str
) -> PatientOut:
    patient = await get_patient_by_id(db, patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    if current_user.role == UserRole.DOCTOR:
        if not current_user.doctor_id or not await doctor_has_patient(
            db, current_user.doctor_id, patient_id
        ):
            await record_audit(
                db,
                actor_user_id=current_user.id,
                actor_role=current_user.role.value,
                action="ACCESS_DENIED",
                resource_type="patient",
                resource_id=str(patient_id),
                ip=ip,
                details={"reason": "doctor_not_assigned"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctors can only view their own assigned patients",
            )

    await record_audit(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        action="PATIENT_VIEW",
        resource_type="patient",
        resource_id=str(patient_id),
        ip=ip,
        details={"mrn": mask_mrn(patient.mrn), "name": mask_name(patient.first_name)},
        commit=True,
    )
    return serialize_patient_for_role(patient, current_user.role)


async def update_patient_service(
    db: AsyncSession, patient_id: uuid.UUID, payload: PatientUpdate, current_user: User, ip: str
) -> PatientOut:
    patient = await get_patient_by_id(db, patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(patient, k, v)
    await record_audit(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        action="PATIENT_UPDATE",
        resource_type="patient",
        resource_id=str(patient_id),
        ip=ip,
        details={"mrn": patient.mrn, "fields": list(payload.model_dump(exclude_unset=True).keys())},
    )
    await db.commit()
    await db.refresh(patient)
    return serialize_patient_for_role(patient, current_user.role)


async def search_patients_service(
    db: AsyncSession, q: str, limit: int, current_user: User, ip: str
) -> list[PatientOut]:
    rows = await search_patients_repo(db, q=q, limit=limit)
    await record_audit(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        action="PATIENT_SEARCH",
        resource_type="patient",
        resource_id="search",
        ip=ip,
        details={"query": q, "count": len(rows)},
        commit=True,
    )
    return [serialize_patient_for_role(p, current_user.role) for p in rows]
