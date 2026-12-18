from pathlib import Path
import json
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_hl7_and_json_to_fhir_conversion(client: AsyncClient, seeded_entities: dict):
    login = await client.post(
        "/auth/login",
        data={"username": "doctor@test.demo", "password": seeded_entities["password"]},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    samples_dir = Path(__file__).resolve().parent.parent / "samples"
    oru = (samples_dir / "oru_r01.hl7").read_text(encoding="utf-8")
    r_oru = await client.post("/fhir/convert", json={"format": "hl7v2", "message": oru}, headers=headers)
    assert r_oru.status_code == 200
    bundle = r_oru.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["total"] == 4  # 1 Patient + 3 Observations
    assert bundle["entry"][0]["resource"]["gender"] == "female"

    adt = (samples_dir / "adt_a01.hl7").read_text(encoding="utf-8")
    r_adt = await client.post("/fhir/convert", json={"format": "hl7v2", "message": adt}, headers=headers)
    assert r_adt.status_code == 200
    assert r_adt.json()["total"] == 1

    pat_json = json.loads((samples_dir / "patient.json").read_text(encoding="utf-8"))
    r_json = await client.post("/fhir/convert", json={"format": "json", "payload": pat_json}, headers=headers)
    assert r_json.status_code == 200
    assert r_json.json()["total"] == 2

    bad = await client.post("/fhir/convert", json={"format": "hl7v2", "message": "BAD|123"}, headers=headers)
    assert bad.status_code == 422
