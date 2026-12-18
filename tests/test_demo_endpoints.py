import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_web_root_health_and_demo_endpoints(client: AsyncClient, seeded_entities: dict):
    root = await client.get("/")
    assert root.status_code == 200
    assert "AIG MediBridge" in root.text

    hr = await client.get("/health/ready")
    assert hr.status_code == 200
    assert hr.json()["postgres"] == "ok"

    stats = await client.get("/demo/stats")
    assert stats.status_code == 200
    assert stats.json()["patients"] >= 1

    creds = await client.get("/demo/credentials")
    assert creds.status_code == 200
    assert len(creds.json()) == 4

    login = await client.post(
        "/auth/login",
        data={"username": "admin@test.demo", "password": seeded_entities["password"]},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Trigger an audit entry first then test tamper protection
    await client.get(f"/patients/{seeded_entities['patient'].id}", headers=headers)
    tamper = await client.post("/demo/try-tamper-audit", headers=headers)
    assert tamper.status_code == 200
    assert tamper.json()["blocked"] is True
