import uuid
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lab_result import LabResult, WebhookEvent
from app.repositories.patient_repo import get_patient_by_mrn
from app.schemas.lab import LISWebhookAccepted, LISWebhookPayload
from app.services.audit_service import record_audit
from app.services.idempotency import acquire_idempotency_key
from app.worker.tasks import sync_lab_result_to_erp


async def ingest_lis_result_service(
    db: AsyncSession,
    *,
    payload: LISWebhookPayload,
    idempotency_key: str,
    actor_user_id: uuid.UUID | None,
    actor_role: str,
    ip: str,
) -> tuple[int, LISWebhookAccepted]:
    # Layer 1: Redis fast-path check
    is_new_in_redis = await acquire_idempotency_key(idempotency_key)
    if not is_new_in_redis:
        existing_res = await db.execute(
            select(LabResult).where(LabResult.idempotency_key == idempotency_key)
        )
        existing = existing_res.scalar_one_or_none()
        if existing:
            return status.HTTP_200_OK, LISWebhookAccepted(
                status="duplicate",
                lab_result_id=existing.id,
                patient_linked=existing.patient_id is not None,
            )

    # Layer 2: DB UNIQUE constraint source of truth
    existing_res = await db.execute(
        select(LabResult).where(LabResult.idempotency_key == idempotency_key)
    )
    existing = existing_res.scalar_one_or_none()
    if existing:
        return status.HTTP_200_OK, LISWebhookAccepted(
            status="duplicate",
            lab_result_id=existing.id,
            patient_linked=existing.patient_id is not None,
        )

    patient = await get_patient_by_mrn(db, payload.patient_mrn)
    val_num = float(payload.value) if isinstance(payload.value, (int, float)) else None
    val_txt = str(payload.value) if val_num is None else None

    lab_row = LabResult(
        idempotency_key=idempotency_key,
        patient_mrn=payload.patient_mrn,
        patient_id=patient.id if patient else None,
        test_code=payload.test_code,
        test_name=payload.test_name,
        value_numeric=val_num,
        value_text=val_txt,
        unit=payload.unit,
        reference_range=payload.reference_range,
        abnormal_flag=payload.abnormal_flag,
        collected_at=payload.collected_at,
        resulted_at=payload.resulted_at,
        source_system=payload.source_system,
    )
    db.add(lab_row)
    try:
        await db.flush()
        db.add(
            WebhookEvent(
                idempotency_key=idempotency_key,
                payload=payload.model_dump(mode="json"),
                outcome="ACCEPTED",
            )
        )
        await record_audit(
            db,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="LAB_RESULT_CREATE",
            resource_type="lab_result",
            resource_id=str(lab_row.id),
            ip=ip,
            details={
                "patient_mrn": payload.patient_mrn,
                "test_code": payload.test_code,
                "patient_linked": patient is not None,
            },
        )
        await db.commit()
        await db.refresh(lab_row)
    except IntegrityError:
        await db.rollback()
        dup_res = await db.execute(
            select(LabResult).where(LabResult.idempotency_key == idempotency_key)
        )
        dup = dup_res.scalar_one_or_none()
        if dup:
            return status.HTTP_200_OK, LISWebhookAccepted(
                status="duplicate",
                lab_result_id=dup.id,
                patient_linked=dup.patient_id is not None,
            )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate idempotency key")

    # Enqueue Celery task AFTER transaction commits
    sync_lab_result_to_erp.delay(str(lab_row.id))

    return status.HTTP_202_ACCEPTED, LISWebhookAccepted(
        status="accepted",
        lab_result_id=lab_row.id,
        patient_linked=patient is not None,
    )
