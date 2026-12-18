from datetime import timedelta
import pytest
from httpx import AsyncClient

from app.core.security import create_token


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/auth/login", data={"username": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_login_bad_password_and_expired_token(client: AsyncClient, seeded_entities: dict):
    bad = await client.post("/auth/login", data={"username": "admin@test.demo", "password": "wrong"})
    assert bad.status_code == 401

    expired = create_token(
        str(seeded_entities["users"]["ADMIN"].id),
        "ADMIN",
        expires_delta=timedelta(seconds=-10),
    )
    me_exp = await client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert me_exp.status_code == 401

    unauth = await client.get("/patients")
    assert unauth.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role,method,path,expected",
    [
        ("ADMIN", "GET", "/audit-logs", 200),
        ("DOCTOR", "GET", "/audit-logs", 403),
        ("RECEPTIONIST", "GET", "/audit-logs", 403),
        ("LAB_TECH", "GET", "/audit-logs", 403),
        ("ADMIN", "GET", "/reports/top-doctors-by-department", 200),
        ("RECEPTIONIST", "GET", "/reports/top-doctors-by-department", 403),
        ("LAB_TECH", "GET", "/users", 403),
        ("ADMIN", "GET", "/users", 200),
    ],
)
async def test_rbac_matrix(
    client: AsyncClient, seeded_entities: dict, role: str, method: str, path: str, expected: int
):
    email = seeded_entities["users"][role].email
    token = await _get_token(client, email, seeded_entities["password"])
    resp = await client.request(method, path, headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == expected
