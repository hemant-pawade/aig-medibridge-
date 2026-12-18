import enum
import uuid
from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AppointmentStatus(str, enum.Enum):
    BOOKED = "BOOKED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("doctors.id", ondelete="RESTRICT"), nullable=False
    )
    slot_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, name="appointment_status"),
        default=AppointmentStatus.BOOKED,
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "EXTRACT(MINUTE FROM (slot_time AT TIME ZONE 'UTC')) IN (0, 15, 30, 45) "
            "AND EXTRACT(SECOND FROM (slot_time AT TIME ZONE 'UTC')) = 0",
            name="ck_appointments_15min_boundary",
        ),
        Index(
            "uq_appointments_doctor_slot_booked",
            "doctor_id",
            "slot_time",
            unique=True,
            postgresql_where=text("status = 'BOOKED'"),
        ),
        Index("ix_appointments_doctor_slot", "doctor_id", "slot_time"),
        Index("ix_appointments_patient_slot_desc", "patient_id", text("slot_time DESC")),
        Index(
            "ix_appointments_status_booked",
            "status",
            postgresql_where=text("status = 'BOOKED'"),
        ),
    )
