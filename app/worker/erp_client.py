import httpx
from app.core.config import get_settings


class ERPTemporaryError(Exception):
    """Raised when the downstream ERP/SAP service returns a transient 5xx or fails."""


def post_result_to_erp(payload: dict) -> str:
    settings = get_settings()
    url = f"{settings.ERP_BASE_URL.rstrip('/')}/mock-erp/post-result"
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(url, json=payload)
        if resp.status_code >= 500:
            raise ERPTemporaryError(f"ERP transient error: HTTP {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        return str(data.get("erp_reference", "SAP-REF-OK"))
