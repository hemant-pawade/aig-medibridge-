"""PL/pgSQL visit summary function and append-only audit trigger

Revision ID: 0002_sql_function_and_triggers
Revises: 0001_initial
Create Date: 2026-12-18
"""
from typing import Sequence, Union
from alembic import op

revision: str = "0002_sql_function_and_triggers"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION get_patient_visit_summary(p_patient_id uuid)
        RETURNS TABLE (
            mrn text,
            total_visits bigint,
            completed_visits bigint,
            cancelled_visits bigint,
            first_visit timestamptz,
            last_visit timestamptz,
            distinct_doctors bigint,
            distinct_departments bigint,
            abnormal_lab_count bigint,
            most_visited_department text
        )
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RETURN QUERY
            WITH appt_stats AS (
                SELECT
                    COUNT(*)::bigint AS total_v,
                    COUNT(*) FILTER (WHERE a.status = 'COMPLETED')::bigint AS completed_v,
                    COUNT(*) FILTER (WHERE a.status = 'CANCELLED')::bigint AS cancelled_v,
                    MIN(a.slot_time) AS first_v,
                    MAX(a.slot_time) AS last_v,
                    COUNT(DISTINCT a.doctor_id)::bigint AS dist_docs,
                    COUNT(DISTINCT d.department_id)::bigint AS dist_depts
                FROM appointments a
                JOIN doctors d ON d.id = a.doctor_id
                WHERE a.patient_id = p_patient_id
            ),
            top_dept AS (
                SELECT dep.name
                FROM appointments a
                JOIN doctors d ON d.id = a.doctor_id
                JOIN departments dep ON dep.id = d.department_id
                WHERE a.patient_id = p_patient_id
                GROUP BY dep.name
                ORDER BY COUNT(*) DESC, dep.name ASC
                LIMIT 1
            ),
            lab_stats AS (
                SELECT COUNT(*) FILTER (WHERE lr.abnormal_flag <> 'N')::bigint AS abn_cnt
                FROM lab_results lr
                WHERE lr.patient_id = p_patient_id
            )
            SELECT
                p.mrn::text,
                COALESCE(s.total_v, 0),
                COALESCE(s.completed_v, 0),
        COALESCE(s.cancelled_v, 0),
                s.first_v,
                s.last_v,
                COALESCE(s.dist_docs, 0),
                COALESCE(s.dist_depts, 0),
                COALESCE(l.abn_cnt, 0),
                td.name::text
            FROM patients p
            CROSS JOIN appt_stats s
            CROSS JOIN lab_stats l
            LEFT JOIN top_dept td ON TRUE
            WHERE p.id = p_patient_id;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_logs_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only: % is prohibited', TG_OP;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_immutable_row
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_logs_mutation();
        """
    )

    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_immutable_truncate
        BEFORE TRUNCATE ON audit_logs
        FOR EACH STATEMENT
        EXECUTE FUNCTION prevent_audit_logs_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable_truncate ON audit_logs;")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable_row ON audit_logs;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_logs_mutation();")
    op.execute("DROP FUNCTION IF EXISTS get_patient_visit_summary(uuid);")
