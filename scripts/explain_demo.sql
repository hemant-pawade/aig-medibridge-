-- Run against seeded database (5,000+ or 1,000,000+ patients)
-- 1. Unique B-Tree MRN lookup
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, mrn, first_name, last_name FROM patients WHERE mrn = 'MRN00002500';

-- 2. Composite (last_name, first_name, dob) lookup
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, mrn, dob FROM patients WHERE last_name = 'Sharma' AND first_name = 'Aarav';

-- 3. Trigram GIN fuzzy name search
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, mrn, first_name, last_name FROM patients
WHERE lower(last_name || ' ' || first_name) % 'sharma aarav'
LIMIT 20;

-- 4. Contrast: Un-indexed substring search on address
EXPLAIN (ANALYZE, BUFFERS)
SELECT COUNT(*) FROM patients WHERE address ILIKE '%gachibowli%';
