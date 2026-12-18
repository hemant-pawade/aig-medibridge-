import random
import uuid
from fastapi import APIRouter, HTTPException, status

from app.services.idempotency import get_erp_fail_rate

router = APIRouter(prefix="/mock-erp", tags=["mock-erp"])


@router.post("/post-result")
async def mock_erp_post_result(payload: dict) -> dict:
    fail_rate = await get_erp_fail_rate()
    if fail_rate > 0 and random.random() < fail_rate:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Simulated SAP/ERP temporary outage",
        )
    return {
        "status": "posted",
        "erp_reference": f"SAP-{uuid.uuid4().hex[:8].upper()}",
        "lab_result_id": payload.get("lab_result_id"),
    }
