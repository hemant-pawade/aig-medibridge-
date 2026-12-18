from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus
from app.models.lab_result import AbnormalFlag, LabResult


@pytest.mark.asyncio
async def test_visit_summary_function_and_dense_rank_report(
    client: AsyncClient, db_session: AsyncSession, seeded_entities: dict
):
    pat = seeded_entities["patient"]
    doc1 = seeded_entities["doctor"]
    doc2 = seeded_entities["doctor2"]
    admin = seeded_entities["users"]["ADMIN"]
    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(days=5)

    # Tie: doc1 and doc2 both have 2 completed visits
    db_session.add_all(
        [
            Appointment(patient_id=pat.id, doctor_id=doc1.id, slot_time=base, status=AppointmentStatus.COMPLETED, reason="V1", created_by=admin.id),
            Appointment(patient_id=pat.id, doctor_id=doc1.id, slot_time=base + timedelta(minutes=15), status=AppointmentStatus.COMPLETED, reason="V2", created_by=admin.id),
            Appointment(patient_id=pat.id, doctor_id=doc2.id, slot_time=base + timedelta(minutes=30), status=AppointmentStatus.COMPLETED, reason="V3", created_by=admin.id),
            Appointment(patient_id=pat.id, doctor_id=doc2.id, slot_time=base + timedelta(minutes=45), status=AppointmentStatus.COMPLETED, reason="V4", created_by=admin.id),
            Appointment(patient_id=pat.id, doctor_id=doc1.id, slot_time=base + timedelta(hours=1), status=AppointmentStatus.CANCELLED, reason="V5", created_by=admin.id),
        ]
    )
    db_session.add(
        LabResult(
            idempotency_key="sql-fn-lab-1",
            patient_mrn=pat.mrn,
            patient_id=pat.id,
            test_code="HBA1C",
            test_name="HbA1c",
            value_numeric=7.8,
            unit="%",
            reference_range="4.0-5.6",
            abnormal_flag=AbnormalFlag.H,
            collected_at=base,
            resulted_at=base + timedelta(minutes=30),
            source_system="LIS",
        )
    )
    await db_session.commit()

    login = await client.post(
        "/auth/login",
        data={"username": "admin@test.demo", "password": seeded_entities["password"]},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    summary = await client.get(f"/patients/{pat.id}/visit-summary", headers=headers)
    assert summary.status_code == 200
    s = summary.json()
    assert s["total_visits"] == 5
    assert s["completed_visits"] == 4
    assert s["cancelled_visits"] == 1
    assert s["distinct_doctors"] == 2
    assert s["abnormal_lab_count"] == 1
    assert s["most_visited_department"] == "Cardiology"

    rep = await client.get("/reports/top-doctors-by-department?top=3", headers=headers)
    assert rep.status_code == 200
    rows = rep.json()
    assert len(rows) == 2
    assert rows[0]["dept_rank"] == 1
    assert rows[1]["dept_rank"] == 1  # Tied ranks via DENSE_RANK
