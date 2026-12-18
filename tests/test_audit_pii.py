import logging
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import PIIMaskingFilter
from app.core.pii import mask_dob, mask_email, mask_free_text, mask_mrn, mask_name, mask_phone


def test_pii_maskers_and_logging_filter(caplog):
    assert mask_phone("+919876543210").endswith("3210")
    assert "987654" not in mask_phone("+919876543210")
    assert mask_email("aarav.sharma@example.com") == "a***@e***.com"
    assert mask_name("Aarav Sharma") == "A*** S***"
    assert mask_mrn("MRN10000001") == "MRN****0001"
    assert mask_dob("1990-05-14") == "1990-**-**"
    masked = mask_free_text("Patient MRN10000001 phone +919876543210 email aarav@example.com")
    assert "9876543210" not in masked
    assert "aarav@example.com" not in masked

    logger = logging.getLogger("test.pii")
    logger.addFilter(PIIMaskingFilter())
    with caplog.at_level(logging.INFO):
        logger.info("Viewing +919876543210 email aarav@example.com")
    assert "9876543210" not in caplog.text
    assert "aarav@example.com" not in caplog.text


@pytest.mark.asyncio
async def test_audit_immutability_and_patient_view_audit(
    client: AsyncClient, db_session: AsyncSession, seeded_entities: dict
):
    login = await client.post(
        "/auth/login",
        data={"username": "admin@test.demo", "password": seeded_entities["password"]},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    pat_id = seeded_entities["patient"].id
    r = await client.get(f"/patients/{pat_id}", headers=headers)
    assert r.status_code == 200

    logs = (await client.get("/audit-logs", headers=headers)).json()
    assert any(l["action"] == "PATIENT_VIEW" for l in logs)

    with pytest.raises(DBAPIError):
        await db_session.execute(text("UPDATE audit_logs SET action = 'TAMPERED'"))
        await db_session.commit()
    await db_session.rollback()

    with pytest.raises(DBAPIError):
        await db_session.execute(text("DELETE FROM audit_logs"))
        await db_session.commit()
    await db_session.rollback()
