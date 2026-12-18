import uuid
from datetime import datetime
from typing import Union
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.models.lab_result import AbnormalFlag, ERPSyncStatus


class LISWebhookPayload(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=255)
    patient_mrn: str = Field(..., pattern=r"^MRN\d{6,12}$")
    test_code: str = Field(..., min_length=1, max_length=64)
    test_name: str = Field(..., min_length=1, max_length=200)
    value: Union[float, int, str]
    unit: str = Field(..., min_length=1, max_length=64)
    reference_range: str = Field(..., min_length=1, max_length=128)
    abnormal_flag: AbnormalFlag
    collected_at: datetime
    resulted_at: datetime
    source_system: str = Field(..., min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_timestamps(self) -> "LISWebhookPayload":
        if self.resulted_at < self.collected_at:
            raise ValueError("resulted_at must be >= collected_at")
        return self


class LISWebhookAccepted(BaseModel):
    status: str
    lab_result_id: uuid.UUID
    patient_linked: bool = True


class LabResultOut(BaseModel):
    id: uuid.UUID
    idempotency_key: str
    patient_mrn: str
    patient_id: uuid.UUID | None
    test_code: str
    test_name: str
    value_numeric: float | None
    value_text: str | None
    unit: str
    reference_range: str
    abnormal_flag: AbnormalFlag
    collected_at: datetime
    resulted_at: datetime
    source_system: str
    erp_sync_status: ERPSyncStatus
    erp_sync_attempts: int
    erp_reference: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
