import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_db
from app.models.lab_result import LabResult
from app.models.user import User, UserRole
from app.schemas.lab import LabResultOut

router = APIRouter(prefix="/lab-results", tags=["lab"])


@router.get("/{lab_result_id}", response_model=LabResultOut)
async def get_lab_result(
    lab_result_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[
        User, Depends(require_roles(UserRole.ADMIN, UserRole.DOCTOR, UserRole.LAB_TECH))
    ],
) -> LabResultOut:
    res = await db.execute(select(LabResult).where(LabResult.id == lab_result_id))
    row = res.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab result not found")
    return LabResultOut.model_validate(row)
