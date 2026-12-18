from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_token, decode_token, verify_password
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.services.audit_service import record_audit
from app.services.idempotency import get_async_redis


async def login_user(
    db: AsyncSession, *, email: str, password: str, ip: str
) -> TokenResponse:
    settings = get_settings()
    r = get_async_redis()
    fail_key = f"login_fail:{email.lower()}:{ip}"

    try:
        fails = int(await r.get(fail_key) or 0)
        if fails >= 5:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again in 15 minutes.",
            )
    except HTTPException:
        raise
    except Exception:
        pass

    res = await db.execute(select(User).where(User.email == email.lower(), User.is_active.is_(True)))
    user = res.scalar_one_or_none()
    if not user or not verify_password(password, user.hashed_password):
        try:
            pipe = r.pipeline()
            pipe.incr(fail_key)
            pipe.expire(fail_key, 900)
            await pipe.execute()
        except Exception:
            pass
        await record_audit(
            db,
            actor_user_id=user.id if user else None,
            actor_role=user.role.value if user else "ANONYMOUS",
            action="LOGIN_FAILED",
            resource_type="auth",
            resource_id=email,
            ip=ip,
            details={"email": email},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    try:
        await r.delete(fail_key)
    except Exception:
        pass

    doctor_id_str = str(user.doctor_id) if user.doctor_id else None
    access = create_token(str(user.id), user.role.value, "access", doctor_id=doctor_id_str)
    refresh = create_token(str(user.id), user.role.value, "refresh", doctor_id=doctor_id_str)

    await record_audit(
        db,
        actor_user_id=user.id,
        actor_role=user.role.value,
        action="LOGIN",
        resource_type="auth",
        resource_id=str(user.id),
        ip=ip,
        details={"email": user.email},
        commit=True,
    )

    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


async def refresh_access_token(db: AsyncSession, refresh_token: str) -> TokenResponse:
    settings = get_settings()
    try:
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
        sub = payload["sub"]
        role = payload["role"]
        doctor_id = payload.get("doctor_id")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    access = create_token(sub, role, "access", doctor_id=doctor_id)
    new_refresh = create_token(sub, role, "refresh", doctor_id=doctor_id)
    return TokenResponse(
        access_token=access,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
