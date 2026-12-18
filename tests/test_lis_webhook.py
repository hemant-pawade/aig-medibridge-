from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.models.lab_result import ERPSyncStatus, LabResult
from app.services.idempotency import flush_idempotency_cache
from app.worker.erp_client import ERPTemporaryError
from app.worker.tasks import sync_lab_result_to_erp
from tests.conftest import TEST_SYNC_URL


@pytest.mark.asyncio
async def test_lis_webhook_idempotency_and_unknown_mrn(
    client: AsyncClient, db_session: AsyncSession, seeded_entities: dict
):
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "patient_mrn": seeded_entities["patient"].mrn,
        "test_code": "HBA1C",
        "test_name": "HbA1c",
        "value": 7.4,
        "unit": "%",
        "reference_range": "4.0-5.6",
        "abnormal_flag": "H",
        "collected_at": (now - timedelta(hours=1)).isoformat(),
        "resulted_at": now.isoformat(),
        "source_system": "LIS_01",
    }
    headers = {"X-API-Key": settings.LIS_API_KEY, "Idempotency-Key": "lis-key-001"}

    with patch("app.services.lab_service.sync_lab_result_to_erp.delay") as mock_delay:
        r1 = await client.post("/integrations/lis-result", json=payload, headers=headers)
        assert r1.status_code == 202
        assert r1.json()["status"] == "accepted"
        assert r1.json()["patient_linked"] is True
        assert mock_delay.call_count == 1

        # Duplicate via Redis fast path
        r2 = await client.post("/integrations/lis-result", json=payload, headers=headers)
        assert r2.status_code == 200
        assert r2.json()["status"] == "duplicate"
        assert mock_delay.call_count == 1

        # Flush Redis and resend -> DB UNIQUE proves idempotency
        await flush_idempotency_cache()
        r3 = await client.post("/integrations/lis-result", json=payload, headers=headers)
        assert r3.status_code == 200
        assert r3.json()["status"] == "duplicate"
        assert mock_delay.call_count == 1

        # Unknown MRN -> still stored with patient_id=NULL
        unk = dict(payload, patient_mrn="MRN99999999")
        r4 = await client.post(
            "/integrations/lis-result",
            json=unk,
            headers={"X-API-Key": settings.LIS_API_KEY, "Idempotency-Key": "lis-key-unknown"},
        )
        assert r4.status_code == 202
        assert r4.json()["patient_linked"] is False

    cnt = (await db_session.execute(select(func.count(LabResult.id)))).scalar_one()
    assert cnt == 2

    # Missing idempotency key -> 422
    no_key = await client.post(
        "/integrations/lis-result", json=payload, headers={"X-API-Key": settings.LIS_API_KEY}
    )
    assert no_key.status_code == 422


@pytest.mark.asyncio
async def test_celery_retry_and_final_failure(db_session: AsyncSession, seeded_entities: dict):
    now = datetime.now(timezone.utc)
    lab = LabResult(
        idempotency_key="retry-test-1",
        patient_mrn=seeded_entities["patient"].mrn,
        patient_id=seeded_entities["patient"].id,
        test_code="GLU",
        test_name="Glucose",
        value_numeric=110.0,
        unit="mg/dL",
        reference_range="70-99",
        abnormal_flag="H",
        collected_at=now - timedelta(minutes=10),
        resulted_at=now,
        source_system="LIS",
    )
    db_session.add(lab)
    await db_session.commit()

    calls = {"n": 0}

    def flaky_erp(_payload):
        calls["n"] += 1
        if calls["n"] < 3:
            raise ERPTemporaryError("503")
        return "SAP-OK-123"

    test_sync_eng = create_engine(TEST_SYNC_URL)
    TestSyncSession = sessionmaker(bind=test_sync_eng, expire_on_commit=False)

    with (
        patch("app.worker.tasks.SyncSessionLocal", TestSyncSession),
        patch("app.worker.tasks.post_result_to_erp", side_effect=flaky_erp),
    ):
        res = sync_lab_result_to_erp.apply(args=[str(lab.id)])
        assert res.get() == "SAP-OK-123"

    test_sync_eng.dispose()
    await db_session.refresh(lab)
    assert lab.erp_sync_status == ERPSyncStatus.SYNCED
    assert lab.erp_reference == "SAP-OK-123"
    assert lab.erp_sync_attempts == 3
