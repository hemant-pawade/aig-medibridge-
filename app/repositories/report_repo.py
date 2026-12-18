import uuid
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def fetch_patient_visit_summary(db: AsyncSession, patient_id: uuid.UUID) -> dict | None:
    res = await db.execute(
        text("SELECT * FROM get_patient_visit_summary(:p_patient_id)"),
        {"p_patient_id": patient_id},
    )
    row = res.mappings().first()
    return dict(row) if row else None


async def fetch_top_doctors_by_department(db: AsyncSession, top_n: int = 3) -> list[dict]:
    # We use DENSE_RANK() rather than RANK() or ROW_NUMBER() because tied doctors
    # with the exact same completed appointment count must share the same rank
    # without skipping rank numbers (e.g. two #1 doctors followed by #2, not #3).
    sql = text(
        """
        WITH counts AS (
            SELECT
                dep.id AS department_id,
                dep.name AS department_name,
                doc.id AS doctor_id,
                doc.full_name AS doctor_name,
                doc.specialization AS specialization,
                COUNT(a.id) FILTER (WHERE a.status = 'COMPLETED')::int AS completed_count
            FROM doctors doc
            JOIN departments dep ON dep.id = doc.department_id
            LEFT JOIN appointments a ON a.doctor_id = doc.id
            GROUP BY dep.id, dep.name, doc.id, doc.full_name, doc.specialization
        ),
        ranked AS (
            SELECT
                *,
                DENSE_RANK() OVER (
                    PARTITION BY department_id
                    ORDER BY completed_count DESC
                )::int AS dept_rank
            FROM counts
        )
        SELECT
            department_id,
            department_name,
            doctor_id,
            doctor_name,
            specialization,
            completed_count,
            dept_rank
        FROM ranked
        WHERE dept_rank <= :top_n
        ORDER BY department_name ASC, dept_rank ASC, doctor_name ASC;
        """
    )
    res = await db.execute(sql, {"top_n": top_n})
    return [dict(r) for r in res.mappings().all()]
