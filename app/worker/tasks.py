import logging
import uuid
from datetime import datetime, timedelta, timezone
import httpx
from sqlalchemy import select

from app.core.pii import mask_mrn
from app.db.session import SyncSessionLocal
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.lab_result import ERPSyncStatus, LabResult
from app.models.patient import Patient
from app.worker.celery_app import celery_app
from app.worker.erp_client import ERPTemporaryError, post_result_to_erp

logger = logging.getLogger("app.worker")


@celery_app.task(
    bind=True,
    autoretry_for=(ERPTemporaryError, httpx.HTTPError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
    acks_late=True,
)
def sync_lab_result_to_erp(self, lab_result_id: str) -> str:
    rid = uuid.UUID(lab_result_id)
    with SyncSessionLocal() as db:
        lab = db.execute(select(LabResult).where(LabResult.id == rid)).scalar_one_or_none()
        if not lab:
            return "not_found"
        lab.erp_sync_attempts += 1
        db.commit()

        payload = {
            "lab_result_id": str(lab.id),
            "patient_mrn": lab.patient_mrn,
            "test_code": lab.test_code,
            "abnormal_flag": lab.abnormal_flag.value,
        }
        try:
            erp_ref = post_result_to_erp(payload)
            lab.erp_sync_status = ERPSyncStatus.SYNCED
            lab.erp_reference = erp_ref
            db.commit()
            logger.info("ERP synced lab_result_id=%s ref=%s", lab_result_id, erp_ref)
            return erp_ref
        except (ERPTemporaryError, httpx.HTTPError) as exc:
            if self.request.retries >= self.max_retries:
                lab.erp_sync_status = ERPSyncStatus.FAILED
                db.add(
                    AuditLog(
                        actor_user_id=None,
                        actor_role="SYSTEM_WORKER",
                        action="ERP_SYNC_FAILED",
                        resource_type="lab_result",
                        resource_id=lab_result_id,
                        ip="127.0.0.1",
                        request_id="celery-worker",
                        details={
                            "patient_mrn": mask_mrn(lab.patient_mrn),
                            "attempts": lab.erp_sync_attempts,
                            "error": str(exc),
                        },
                    )
                )
                db.commit()
            raise


@celery_app.task
def requeue_stuck_lab_results() -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
    count = 0
    with SyncSessionLocal() as db:
        rows = (
            db.execute(
                select(LabResult).where(
                    (
                        (LabResult.erp_sync_status == ERPSyncStatus.PENDING)
                        & (LabResult.created_at < cutoff)
                    )
                    | (
                        (LabResult.erp_sync_status == ERPSyncStatus.FAILED)
                        & (LabResult.erp_sync_attempts < 10)
                    )
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            sync_lab_result_to_erp.delay(str(row.id))
            count += 1
    logger.info("Re-enqueued %d stuck/failed lab results", count)
    return count


@celery_app.task
def send_appointment_reminders() -> int:
    now = datetime.now(timezone.utc)
    tomorrow = now + timedelta(days=1)
    sent = 0
    with SyncSessionLocal() as db:
        rows = db.execute(
            select(Appointment, Patient)
            .join(Patient, Patient.id == Appointment.patient_id)
            .where(
                Appointment.status == AppointmentStatus.BOOKED,
                Appointment.slot_time >= now,
                Appointment.slot_time <= tomorrow,
            )
        ).all()
        for appt, patient in rows:
            logger.info(
                "Reminder queued for mrn=%s slot=%s",
                mask_mrn(patient.mrn),
                appt.slot_time.isoformat(),
            )
            sent += 1
    return sent
