import uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.core.pii import mask_dict
from app.models.audit import AuditLog


async def record_audit(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    ip: str = "127.0.0.1",
    details: dict | None = None,
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        ip=ip,
        request_id=request_id_ctx.get("-"),
        details=mask_dict(details or {}),
    )
    db.add(entry)
    if commit:
        await db.commit()
        await db.refresh(entry)
    return entry
