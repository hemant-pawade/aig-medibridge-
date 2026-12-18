import asyncio
from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus


@pytest.mark.asyncio
async def test_20_way_concurrent_booking_and_rebook_after_cancel(
    client: AsyncClient, db_session: AsyncSession, seeded_entities: dict
):
    login = await client.post(
        "/auth/login",
        data={"username": "reception@test.demo", "password": seeded_entities["password"]},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    slot = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    payload = {
        "patient_id": str(seeded_entities["patient"].id),
        "doctor_id": str(seeded_entities["doctor"].id),
        "slot_time": slot.isoformat(),
        "reason": "Concurrency race test",
    }

    responses = await asyncio.gather(
        *[client.post("/appointments", json=payload, headers=headers) for _ in range(20)]
    )
    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 1
    assert statuses.count(409) == 19

    booked_appt = next(r.json() for r in responses if r.status_code == 201)

    cnt = (
        await db_session.execute(
            select(func.count(Appointment.id)).where(
                Appointment.doctor_id == seeded_entities["doctor"].id,
                Appointment.slot_time == slot,
                Appointment.status == AppointmentStatus.BOOKED,
            )
        )
    ).scalar_one()
    assert cnt == 1

    # Cancel and verify same slot can be rebooked
    del_resp = await client.delete(f"/appointments/{booked_appt['id']}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "CANCELLED"

    rebook = await client.post("/appointments", json=payload, headers=headers)
    assert rebook.status_code == 201
