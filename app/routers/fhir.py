from typing import Annotated, Any
from fastapi import APIRouter, Depends

from app.core.deps import require_roles
from app.models.user import User, UserRole
from app.schemas.fhir import FHIRConvertRequest
from app.services.hl7_fhir import convert_hl7v2_to_fhir, convert_json_to_fhir

router = APIRouter(prefix="/fhir", tags=["fhir"])


@router.post("/convert")
async def convert_to_fhir(
    req: FHIRConvertRequest,
    _: Annotated[
        User,
        Depends(
            require_roles(
                UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTIONIST, UserRole.LAB_TECH
            )
        ),
    ],
) -> dict[str, Any]:
    if req.format == "hl7v2":
        return convert_hl7v2_to_fhir(req.message or "")
    return convert_json_to_fhir(req.payload or {})
