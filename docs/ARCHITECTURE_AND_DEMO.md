# AIG MediBridge — Architecture & Live Demo Script

## 1. Architecture Summary
- **Concurrency-Safe Booking (`POST /appointments`):** Locks the `doctors` row with `SELECT ... FOR UPDATE`, checks `BOOKED` slots, and relies on PostgreSQL partial unique index `uq_appointments_doctor_slot_booked` (`WHERE status = 'BOOKED'`) so cancelled slots can be rebooked while concurrent races return `409 Conflict`.
- **Two-Layer Idempotency (`POST /integrations/lis-result`):** Fast-path Redis `SET NX EX 86400` + PostgreSQL `UNIQUE(idempotency_key)` constraint. First delivery returns `202 Accepted` and enqueues `sync_lab_result_to_erp`; duplicates return `200 OK` without creating rows. Unknown MRNs are stored with `patient_id = NULL` so no lab data is lost.
- **Immutable Audit & PII Masking:** `audit_logs` has PostgreSQL `BEFORE UPDATE OR DELETE OR TRUNCATE` triggers raising an exception. `PIIMaskingFilter` masks phones, emails, MRNs, names, DOBs, and Aadhaar-like numbers in logs and audit `details`.

## 2. 2-Minute Live Demo Script
- **0:00 Role Login:** Open `http://localhost:8000/` -> click **Receptionist** chip (`POST /auth/login`).
- **0:20 Double-Booking Race:** Open Card 1 -> click **Fire 20 concurrent requests** -> show `1x 201 Booked` and `19x 409 Conflict`.
- **0:50 LIS Webhook:** Switch to **Lab Tech** -> open Card 2 -> click **Send** (`202 Queued`) -> click **Send again** (`200 Duplicate`).
- **1:20 RBAC & Audit:** Switch to **Admin** -> open Card 3 -> click **Test RBAC**, **Load Audit Logs**, and **Try to Tamper** (shows PostgreSQL trigger error).
- **1:45 HL7 to FHIR:** Open Card 4 -> convert `ORU^R01` into a FHIR R4 `Bundle`.
- **2:00 Close:** Open `/docs` (Swagger UI).

## 3. Likely Interviewer Q&A
- **Why DB constraint + `SELECT FOR UPDATE` instead of `if exists` in Python?** Python checks suffer from TOCTOU race conditions; Postgres row locks + partial unique index guarantee atomicity.
- **Why `DENSE_RANK()` instead of `RANK()` or `ROW_NUMBER()`?** Ties share the same rank without skipping subsequent rank numbers.
- **How to scale to 10M+ patients?** B-Tree composite indexes, `pg_trgm` GIN index for fuzzy name search, cursor pagination, and monthly range partitioning on `audit_logs`.
