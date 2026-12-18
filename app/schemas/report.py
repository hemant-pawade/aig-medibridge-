import uuid
from datetime import datetime
from pydantic import BaseModel


class TopDoctorRow(BaseModel):
    department_id: uuid.UUID
    department_name: str
    doctor_id: uuid.UUID
    doctor_name: str
    specialization: str
    completed_count: int
    dept_rank: int


class AuditLogOut(BaseModel):
    id: int
    occurred_at: datetime
    actor_user_id: uuid.UUID | None
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    ip: str
    request_id: str
    details: dict
