# How I Analyzed, Designed & Built AIG MediBridge (Interview Walkthrough)

If the interviewer asks: **"How did you start analyzing this problem, and how did you build it step by step?"**, walk through these 5 clear steps:

## Step 1: Understand Real Hospital Workflows & Failure Points
Before writing code, I broke a hospital's backend into 4 critical domains and their biggest failure risks:
1. **OPD Booking:** Two receptionists clicking "Book" at the same millisecond -> **Double-booking race condition**.
2. **LIS / SAP Integrations:** Lab machines or ERP webhooks sending duplicate payloads or going down -> **Duplicate billing or lost lab reports**.
3. **Patient Confidentiality:** Staff viewing unauthorized VIP records or tampering with logs -> **IDOR & compliance violations**.
4. **Scale & Legacy Interoperability:** Searching millions of patient records slowly (`Seq Scan`) and parsing legacy HL7 v2 pipe messages into modern FHIR JSON.

## Step 2: Design the Database Schema & Constraints First
I started at the **PostgreSQL** layer rather than the API layer:
- Used **partial unique index** `uq_appointments_doctor_slot_booked` (`WHERE status = 'BOOKED'`) so cancelled slots can still be rebooked.
- Added a UTC-normalized 15-minute `CHECK` constraint on `slot_time`.
- Designed deliberate **indexes**: B-Tree on `mrn`, composite `(last_name, first_name, dob)`, and `pg_trgm` GIN index for fuzzy name search.
- Added a **PL/pgSQL function** (`get_patient_visit_summary`) and **append-only triggers** (`BEFORE UPDATE OR DELETE OR TRUNCATE`) on `audit_logs`.

## Step 3: Build Async FastAPI + Security + Idempotent Queues
- **Booking:** Locked the doctor row (`SELECT ... FOR UPDATE`), checked booked slots, and caught `IntegrityError` -> `409 Conflict`.
- **Webhooks:** Two-layer idempotency (Redis `SET NX EX` fast path + DB `UNIQUE` constraint), returning `202 Accepted` immediately and offloading SAP/ERP sync to **Celery** with exponential backoff retries.
- **Security:** `PyJWT` + `bcrypt` + `Depends(require_roles(...))` + service-layer doctor-own-patient check + `PIIMaskingFilter` so raw phone/email/MRN never hit logs.

## Step 4: Verify Everything Against Real PostgreSQL (Not SQLite)
Because SQLite doesn't support `SELECT ... FOR UPDATE`, partial unique indexes, `pg_trgm`, or PL/pgSQL triggers, I ran all **17 PyTest tests** against real PostgreSQL—including a **20-way `asyncio.gather` concurrency race** (`1x 201`, `19x 409`).

## Step 5: Add a Lightweight Demo UI (`/`) & Docs
I built a single-file Tailwind/JS UI served by FastAPI at `/` alongside `/docs` (Swagger) so anyone can test concurrency, webhook retries, RBAC, audit immutability, and HL7→FHIR in 2 minutes.
