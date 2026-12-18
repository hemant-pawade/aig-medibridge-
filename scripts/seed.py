import argparse
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select, text
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SyncSessionLocal
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import Department, Doctor
from app.models.lab_result import AbnormalFlag, ERPSyncStatus, LabResult
from app.models.patient import Patient
from app.models.user import User, UserRole


DEPARTMENTS = [
    "Medical Gastroenterology",
    "Surgical Gastroenterology",
    "Cardiology",
    "Hepatology",
    "Oncology",
    "General Medicine",
    "Pathology & Lab",
    "Radiology",
]


def seed_all(patient_count: int = 5000) -> None:
    settings = get_settings()
    with SyncSessionLocal() as db:
        # 1. Departments
        dep_map: dict[str, Department] = {}
        for name in DEPARTMENTS:
            dep = db.execute(select(Department).where(Department.name == name)).scalar_one_or_none()
            if not dep:
                dep = Department(name=name)
                db.add(dep)
                db.flush()
            dep_map[name] = dep

        # 2. Doctors (~48 doctors across 8 departments)
        docs = db.execute(select(Doctor)).scalars().all()
        if not docs:
            for d_idx, dep_name in enumerate(DEPARTMENTS):
                for j in range(6):
                    doc = Doctor(
                        full_name=f"Dr. Specialist {d_idx + 1}-{j + 1}",
                        department_id=dep_map[dep_name].id,
                        specialization=dep_name,
                    )
                    db.add(doc)
            db.flush()
            docs = db.execute(select(Doctor)).scalars().all()

        # 3. Demo Users
        demo_users = [
            ("admin@aig.demo", "AIG Admin", UserRole.ADMIN, None),
            ("doctor@aig.demo", "Dr. Demo Physician", UserRole.DOCTOR, docs[0].id),
            ("reception@aig.demo", "OPD Receptionist", UserRole.RECEPTIONIST, None),
            ("lab@aig.demo", "LIS Lab Technician", UserRole.LAB_TECH, None),
        ]
        admin_user = None
        for email, name, role, doc_id in demo_users:
            u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if not u:
                u = User(
                    email=email,
                    full_name=name,
                    hashed_password=hash_password(settings.DEMO_PASSWORD),
                    role=role,
                    doctor_id=doc_id,
                )
                db.add(u)
                db.flush()
            if role == UserRole.ADMIN:
                admin_user = u

        # 4. Bulk insert patients via generate_series
        existing_pat_cnt = db.execute(text("SELECT COUNT(*) FROM patients")).scalar_one()
        if existing_pat_cnt < patient_count:
            to_add = patient_count - existing_pat_cnt
            db.execute(
                text(
                    """
                    INSERT INTO patients (id, mrn, first_name, last_name, dob, gender, phone, email, address)
                    SELECT
                        md5(random()::text || gs::text)::uuid,
                        'MRN' || LPAD((:offset + gs)::text, 8, '0'),
                        (ARRAY['Aarav','Vivaan','Aditya','Sai','Rohan','Ananya','Diya','Priya','Kavya','Neha'])[1 + (gs % 10)],
                        (ARRAY['Sharma','Reddy','Rao','Patel','Nair','Kulkarni','Verma','Iyer','Gupta','Khan'])[1 + ((gs / 10) % 10)],
                        DATE '1965-01-01' + ((gs * 17) % 15000),
                        (ARRAY['M','F'])[1 + (gs % 2)],
                        '+9198' || LPAD(((10000000 + gs) % 99999999)::text, 8, '0'),
                        'patient' || (:offset + gs)::text || '@example.demo',
                        'Gachibowli, Hyderabad'
                    FROM generate_series(1, :to_add) AS gs
                    ON CONFLICT (mrn) DO NOTHING;
                    """
                ),
                {"offset": int(existing_pat_cnt), "to_add": int(to_add)},
            )
            db.flush()

        # 5. Seed completed appointments for DENSE_RANK report + sample lab results
        appt_cnt = db.execute(text("SELECT COUNT(*) FROM appointments")).scalar_one()
        if appt_cnt == 0 and admin_user:
            sample_pats = db.execute(select(Patient).limit(30)).scalars().all()
            base_past = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(days=10)
            for idx, doc in enumerate(docs[:16]):
                completed_n = (idx % 5) + 1
                for k in range(completed_n):
                    db.add(
                        Appointment(
                            patient_id=sample_pats[(idx + k) % len(sample_pats)].id,
                            doctor_id=doc.id,
                            slot_time=base_past + timedelta(hours=idx, minutes=15 * k),
                            status=AppointmentStatus.COMPLETED,
                            reason="Gastroenterology follow-up",
                            created_by=admin_user.id,
                        )
                    )
            for p_idx, pat in enumerate(sample_pats[:10]):
                db.add(
                    LabResult(
                        idempotency_key=f"seed-lab-{p_idx}-{uuid.uuid4().hex[:6]}",
                        patient_mrn=pat.mrn,
                        patient_id=pat.id,
                        test_code="HBA1C",
                        test_name="Glycated Hemoglobin",
                        value_numeric=5.4 + (p_idx % 4) * 0.8,
                        unit="%",
                        reference_range="4.0-5.6",
                        abnormal_flag=AbnormalFlag.H if p_idx % 2 == 0 else AbnormalFlag.N,
                        collected_at=base_past,
                        resulted_at=base_past + timedelta(hours=1),
                        source_system="SEED_LIS",
                        erp_sync_status=ERPSyncStatus.SYNCED,
                        erp_sync_attempts=1,
                        erp_reference=f"SAP-SEED-{p_idx}",
                    )
                )
        db.commit()
        print(f"Seed complete: patients={patient_count}, doctors={len(docs)}, departments={len(DEPARTMENTS)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--patients", type=int, default=5000)
    args = parser.parse_args()
    seed_all(args.patients)
