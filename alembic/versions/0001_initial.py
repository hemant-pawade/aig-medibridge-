"""initial schema with deliberate indexes

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-18
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

    op.create_table(
        "departments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
    )

    op.create_table(
        "doctors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("specialization", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column(
            "role",
            sa.Enum("ADMIN", "DOCTOR", "RECEPTIONIST", "LAB_TECH", name="user_role"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "doctor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("doctors.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "patients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("mrn", sa.String(32), nullable=False, unique=True),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("dob", sa.Date(), nullable=False),
        sa.Column("gender", sa.String(20), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_patients_name_dob", "patients", ["last_name", "first_name", "dob"])
    op.create_index("ix_patients_phone", "patients", ["phone"])
    op.create_index("ix_patients_dob", "patients", ["dob"])
    op.execute(
        "CREATE INDEX ix_patients_full_name_trgm ON patients "
        "USING gin (lower(last_name || ' ' || first_name) gin_trgm_ops);"
    )

    op.create_table(
        "appointments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("patients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "doctor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("doctors.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("slot_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum("BOOKED", "CANCELLED", "COMPLETED", name="appointment_status"),
            nullable=False,
            server_default="BOOKED",
        ),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "EXTRACT(MINUTE FROM (slot_time AT TIME ZONE 'UTC')) IN (0, 15, 30, 45) "
            "AND EXTRACT(SECOND FROM (slot_time AT TIME ZONE 'UTC')) = 0",
            name="ck_appointments_15min_boundary",
        ),
    )
    op.create_index(
        "uq_appointments_doctor_slot_booked",
        "appointments",
        ["doctor_id", "slot_time"],
        unique=True,
        postgresql_where=sa.text("status = 'BOOKED'"),
    )
    op.create_index("ix_appointments_doctor_slot", "appointments", ["doctor_id", "slot_time"])
    op.create_index(
        "ix_appointments_patient_slot_desc",
        "appointments",
        ["patient_id", sa.text("slot_time DESC")],
    )
    op.create_index(
        "ix_appointments_status_booked",
        "appointments",
        ["status"],
        postgresql_where=sa.text("status = 'BOOKED'"),
    )

    op.create_table(
        "lab_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
        sa.Column("patient_mrn", sa.String(32), nullable=False),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("patients.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("test_code", sa.String(64), nullable=False),
        sa.Column("test_name", sa.String(200), nullable=False),
        sa.Column("value_numeric", sa.Float(), nullable=True),
        sa.Column("value_text", sa.String(255), nullable=True),
        sa.Column("unit", sa.String(64), nullable=False),
        sa.Column("reference_range", sa.String(128), nullable=False),
        sa.Column(
            "abnormal_flag",
            sa.Enum("N", "H", "L", "C", name="abnormal_flag"),
            nullable=False,
        ),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resulted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_system", sa.String(100), nullable=False),
        sa.Column(
            "erp_sync_status",
            sa.Enum("PENDING", "SYNCED", "FAILED", name="erp_sync_status"),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("erp_sync_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("erp_reference", sa.String(128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_lab_results_patient_resulted_desc",
        "lab_results",
        ["patient_id", sa.text("resulted_at DESC")],
    )
    op.create_index(
        "ix_lab_results_unsynced",
        "lab_results",
        ["erp_sync_status"],
        postgresql_where=sa.text("erp_sync_status <> 'SYNCED'"),
    )

    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("outcome", sa.String(64), nullable=False),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(50), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.String(128), nullable=False),
        sa.Column("ip", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index(
        "ix_audit_logs_actor_occurred_desc",
        "audit_logs",
        ["actor_user_id", sa.text("occurred_at DESC")],
    )
    op.create_index(
        "ix_audit_logs_resource_occurred_desc",
        "audit_logs",
        ["resource_type", "resource_id", sa.text("occurred_at DESC")],
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("webhook_events")
    op.drop_table("lab_results")
    op.drop_table("appointments")
    op.drop_table("patients")
    op.drop_table("users")
    op.drop_table("doctors")
    op.drop_table("departments")

    op.execute("DROP TYPE IF EXISTS erp_sync_status;")
    op.execute("DROP TYPE IF EXISTS abnormal_flag;")
    op.execute("DROP TYPE IF EXISTS appointment_status;")
    op.execute("DROP TYPE IF EXISTS user_role;")
