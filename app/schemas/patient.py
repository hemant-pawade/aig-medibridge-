import uuid
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PatientCreate(BaseModel):
    mrn: str = Field(..., pattern=r"^MRN\d{6,12}$")
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    dob: date
    gender: str = Field(..., pattern=r"^(M|F|O|U|male|female|other|unknown)$")
    phone: str = Field(..., min_length=7, max_length=32)
    email: EmailStr | None = None
    address: str | None = None


class PatientUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    address: str | None = None


class PatientOut(BaseModel):
    id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str
    dob: date | str | None = None
    gender: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    created_at: datetime | None = None
    model_config = ConfigDict(from_attributes=True)


class PatientVisitSummaryOut(BaseModel):
    mrn: str
    total_visits: int
    completed_visits: int
    cancelled_visits: int
    first_visit: datetime | None = None
    last_visit: datetime | None = None
    distinct_doctors: int
    distinct_departments: int
    abnormal_lab_count: int
    most_visited_department: str | None = None
