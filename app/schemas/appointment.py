import uuid
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.appointment import AppointmentStatus


class AppointmentCreate(BaseModel):
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    slot_time: datetime
    reason: str = Field(..., min_length=2, max_length=500)

    @field_validator("slot_time")
    @classmethod
    def validate_slot_time(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("slot_time must be timezone-aware")
        utc_v = v.astimezone(timezone.utc)
        if utc_v <= datetime.now(timezone.utc):
            raise ValueError("slot_time must be in the future")
        if utc_v.minute not in (0, 15, 30, 45) or utc_v.second != 0 or utc_v.microsecond != 0:
            raise ValueError("slot_time must align to a 15-minute boundary (00, 15, 30, 45)")
        return utc_v


class AppointmentOut(BaseModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    slot_time: datetime
    status: AppointmentStatus
    reason: str
    created_by: uuid.UUID
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DoctorOut(BaseModel):
    id: uuid.UUID
    full_name: str
    department_id: uuid.UUID
    department_name: str | None = None
    specialization: str
    is_active: bool
    model_config = ConfigDict(from_attributes=True)
