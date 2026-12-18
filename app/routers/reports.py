from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_db
from app.models.user import User, UserRole
from app.repositories.report_repo import fetch_top_doctors_by_department
from app.schemas.report import TopDoctorRow

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/top-doctors-by-department", response_model=list[TopDoctorRow])
async def top_doctors_by_department(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    top: int = Query(default=3, ge=1, le=20),
) -> list[TopDoctorRow]:
    rows = await fetch_top_doctors_by_department(db, top_n=top)
    return [TopDoctorRow(**r) for r in rows]
