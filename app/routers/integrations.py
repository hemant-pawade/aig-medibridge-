import hmac
from typing import Annotated
import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.lab import LISWebhookAccepted, LISWebhookPayload
from app.services.lab_service import ingest_lis_result_service

router = APIRouter(prefix="/integrations", tags=["integrations"])


async def _authenticate_lis(
    db: AsyncSession,
    authorization: str | None,
    x_api_key: str | None,
) -> tuple[User | None, str]:
    settings = get_settings()
    if x_api_key:
        if hmac.compare_digest(x_api_key, settings.LIS_API_KEY):
            return None, "LIS_API_KEY"
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid X-API-Key")

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        try:
            payload = decode_token(token)
            res = await db.execute(select(User).where(User.id == payload["sub"], User.is_active.is_(True)))
            user = res.scalar_one_or_none()
            if not user:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user")
            if user.role not in (UserRole.ADMIN, UserRole.LAB_TECH):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Role not allowed")
            return user, user.role.value
        except HTTPException:
            raise
        except (jwt.PyJWTError, ValueError, KeyError):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication")


@router.post("/lis-result", response_model=LISWebhookAccepted)
async def receive_lis_result(
    payload: LISWebhookPayload,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    idempotency_key_hdr: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> LISWebhookAccepted:
    user, actor_role = await _authenticate_lis(db, authorization, x_api_key)
    idem_key = (idempotency_key_hdr or payload.idempotency_key or "").strip()
    if not idem_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key header or idempotency_key body field is required",
        )
    ip = request.client.host if request.client else "127.0.0.1"
    code, body = await ingest_lis_result_service(
        db,
        payload=payload,
        idempotency_key=idem_key,
        actor_user_id=user.id if user else None,
        actor_role=actor_role,
        ip=ip,
    )
    response.status_code = code
    return body
