-- ============================================================
-- RAG Template - PostgreSQL + pgvector Setup
--
-- Docker (recommended): this file is automatically executed
-- inside the 'ragdb' database when the container first starts.
--   docker compose up -d
--
-- Manual (non-Docker): run as a superuser connected to ragdb:
--   psql -U postgres -c "CREATE DATABASE ragdb;"
--   psql -U postgres -d ragdb -f db/setup.sql
-- ============================================================

-- Enable the pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Verify the extension is available
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';

-- The langchain_postgres PGVector store will automatically create
-- the required tables (langchain_pg_collection, langchain_pg_embedding)
-- on first connection. No manual table creation is needed.

-- Optional: Create a dedicated application user with least-privilege access
-- Replace 'rag_user' and 'your_secure_password' with your chosen credentials.
-- DO $$
-- BEGIN
--   IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rag_user') THEN
--     CREATE ROLE rag_user LOGIN PASSWORD 'your_secure_password';
--   END IF;
-- END
-- $$;
-- GRANT CONNECT ON DATABASE ragdb TO rag_user;
-- GRANT USAGE ON SCHEMA public TO rag_user;
-- GRANT CREATE ON SCHEMA public TO rag_user;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA public
--   GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO rag_user;
-- ============================================================
-- DummyTech Solutions Ltd. – Employee Database
-- Based on the HR Policy Handbook
-- ============================================================

-- ── Departments ──────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS departments (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    manager_id  INT  -- FK set after employees are inserted
);

-- ── Employees ────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS employees (
    id                  SERIAL PRIMARY KEY,
    first_name          VARCHAR(50)     NOT NULL,
    last_name           VARCHAR(50)     NOT NULL,
    email               VARCHAR(150)    NOT NULL UNIQUE,
    phone               VARCHAR(30),
    department_id       INT             REFERENCES departments(id),
    job_title           VARCHAR(100)    NOT NULL,
    employment_type     VARCHAR(20)     NOT NULL CHECK (employment_type IN ('Full-Time', 'Part-Time', 'Contract')),
    start_date          DATE            NOT NULL,
    probation_end_date  DATE,
    salary_monthly      NUMERIC(10, 2)  NOT NULL,
    is_remote           BOOLEAN         NOT NULL DEFAULT FALSE,
    is_active           BOOLEAN         NOT NULL DEFAULT TRUE
);

-- ── Leave Balances ───────────────────────────────────────────

CREATE TABLE IF NOT EXISTS leave_balances (
    id                          SERIAL PRIMARY KEY,
    employee_id                 INT  NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    year                        INT  NOT NULL,
    annual_leave_total          INT  NOT NULL DEFAULT 20,
    annual_leave_taken          INT  NOT NULL DEFAULT 0,
    sick_leave_total            INT  NOT NULL DEFAULT 10,
    sick_leave_taken            INT  NOT NULL DEFAULT 0,
    UNIQUE (employee_id, year)
);

-- ── Leave Requests ───────────────────────────────────────────

CREATE TABLE IF NOT EXISTS leave_requests (
    id              SERIAL PRIMARY KEY,
    employee_id     INT         NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    leave_type      VARCHAR(20) NOT NULL CHECK (leave_type IN ('Annual', 'Sick', 'Parental', 'Unpaid')),
    start_date      DATE        NOT NULL,
    end_date        DATE        NOT NULL,
    days            INT         NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected')),
    submitted_on    DATE        NOT NULL,
    notes           TEXT
);

-- ── Performance Reviews ──────────────────────────────────────

CREATE TABLE IF NOT EXISTS performance_reviews (
    id              SERIAL PRIMARY KEY,
    employee_id     INT         NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    review_year     INT         NOT NULL,
    rating          VARCHAR(20) NOT NULL CHECK (rating IN ('Outstanding', 'Exceeds Expectations', 'Meets Expectations', 'Needs Improvement')),
    bonus_eligible  BOOLEAN     NOT NULL DEFAULT FALSE,
    reviewer_notes  TEXT,
    UNIQUE (employee_id, review_year)
);

-- ── Benefits Enrolment ───────────────────────────────────────

CREATE TABLE IF NOT EXISTS benefits_enrolment (
    id                          SERIAL PRIMARY KEY,
    employee_id                 INT     NOT NULL REFERENCES employees(id) ON DELETE CASCADE UNIQUE,
    health_insurance            BOOLEAN NOT NULL DEFAULT TRUE,
    retirement_contribution     BOOLEAN NOT NULL DEFAULT TRUE,
    professional_dev_allowance  NUMERIC(8, 2) NOT NULL DEFAULT 1500.00
);

-- ── Seed: Departments ────────────────────────────────────────

INSERT INTO departments (id, name) VALUES
    (1, 'Engineering'),
    (2, 'Human Resources'),
    (3, 'Product'),
    (4, 'Sales'),
    (5, 'Finance'),
    (6, 'Marketing')
ON CONFLICT DO NOTHING;

-- ── Seed: Employees ──────────────────────────────────────────

INSERT INTO employees (id, first_name, last_name, email, phone, department_id, job_title, employment_type, start_date, probation_end_date, salary_monthly, is_remote, is_active) VALUES
    (1,  'Alice',   'Chen',      'alice.chen@dummytech.com',      '+64 21 111 0001', 1, 'Senior Software Engineer',  'Full-Time', '2021-03-15', NULL,         9500.00, FALSE, TRUE),
    (2,  'James',   'Patel',     'james.patel@dummytech.com',     '+64 21 111 0002', 1, 'Backend Developer',         'Full-Time', '2022-07-01', NULL,         7800.00, TRUE,  TRUE),
    (3,  'Sofia',   'Nguyen',    'sofia.nguyen@dummytech.com',    '+64 21 111 0003', 1, 'Frontend Developer',        'Full-Time', '2023-01-10', NULL,         7500.00, TRUE,  TRUE),
    (4,  'Marcus',  'Williams',  'marcus.williams@dummytech.com', '+64 21 111 0004', 1, 'DevOps Engineer',           'Full-Time', '2020-06-01', NULL,         8200.00, FALSE, TRUE),
    (5,  'Priya',   'Sharma',    'priya.sharma@dummytech.com',    '+64 21 111 0005', 2, 'HR Manager',                'Full-Time', '2019-02-01', NULL,         8500.00, FALSE, TRUE),
    (6,  'Tom',     'Okafor',    'tom.okafor@dummytech.com',      '+64 21 111 0006', 2, 'HR Coordinator',            'Full-Time', '2023-05-15', '2023-08-15', 5500.00, FALSE, TRUE),
    (7,  'Laura',   'Brooks',    'laura.brooks@dummytech.com',    '+64 21 111 0007', 3, 'Product Manager',           'Full-Time', '2020-11-01', NULL,         9000.00, FALSE, TRUE),
    (8,  'Ethan',   'Kim',       'ethan.kim@dummytech.com',       '+64 21 111 0008', 3, 'UX Designer',               'Full-Time', '2022-03-21', NULL,         7200.00, TRUE,  TRUE),
    (9,  'Aisha',   'Mohamed',   'aisha.mohamed@dummytech.com',   '+64 21 111 0009', 4, 'Sales Lead',                'Full-Time', '2021-08-01', NULL,         7000.00, FALSE, TRUE),
    (10, 'Daniel',  'Torres',    'daniel.torres@dummytech.com',   '+64 21 111 0010', 4, 'Account Executive',         'Full-Time', '2023-09-01', '2023-12-01', 6200.00, FALSE, TRUE),
    (11, 'Hannah',  'Scott',     'hannah.scott@dummytech.com',    '+64 21 111 0011', 5, 'Financial Controller',      'Full-Time', '2018-05-14', NULL,         9800.00, FALSE, TRUE),
    (12, 'Raj',     'Iyer',      'raj.iyer@dummytech.com',        '+64 21 111 0012', 5, 'Accountant',                'Full-Time', '2022-10-03', NULL,         6800.00, FALSE, TRUE),
    (13, 'Mia',     'Johnson',   'mia.johnson@dummytech.com',     '+64 21 111 0013', 6, 'Marketing Specialist',      'Full-Time', '2023-02-20', NULL,         6500.00, TRUE,  TRUE),
    (14, 'Oliver',  'Grant',     'oliver.grant@dummytech.com',    '+64 21 111 0014', 6, 'Content Writer',            'Part-Time', '2024-01-08', '2024-04-08', 3200.00, TRUE,  TRUE),
    (15, 'Chloe',   'Nakamura',  'chloe.nakamura@dummytech.com',  '+64 21 111 0015', 1, 'Junior Developer',          'Full-Time', '2025-11-01', '2026-02-01', 6000.00, FALSE, TRUE)
ON CONFLICT DO NOTHING;

UPDATE departments SET manager_id = 1  WHERE id = 1;
UPDATE departments SET manager_id = 5  WHERE id = 2;
UPDATE departments SET manager_id = 7  WHERE id = 3;
UPDATE departments SET manager_id = 9  WHERE id = 4;
UPDATE departments SET manager_id = 11 WHERE id = 5;
UPDATE departments SET manager_id = 13 WHERE id = 6;

-- ── Seed: Leave Balances (2026) ──────────────────────────────

INSERT INTO leave_balances (employee_id, year, annual_leave_total, annual_leave_taken, sick_leave_total, sick_leave_taken) VALUES
    (1,  2026, 20, 5,  10, 0),
    (2,  2026, 20, 3,  10, 2),
    (3,  2026, 20, 0,  10, 1),
    (4,  2026, 20, 8,  10, 0),
    (5,  2026, 20, 4,  10, 0),
    (6,  2026, 20, 1,  10, 0),
    (7,  2026, 20, 6,  10, 1),
    (8,  2026, 20, 2,  10, 0),
    (9,  2026, 20, 0,  10, 3),
    (10, 2026, 20, 0,  10, 0),
    (11, 2026, 20, 10, 10, 2),
    (12, 2026, 20, 3,  10, 1),
    (13, 2026, 20, 2,  10, 0),
    (14, 2026, 20, 0,  10, 0),
    (15, 2026, 20, 0,  10, 0)
ON CONFLICT DO NOTHING;

-- ── Seed: Leave Requests ─────────────────────────────────────

INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, days, status, submitted_on, notes) VALUES
    (1,  'Annual',   '2026-04-07', '2026-04-11', 5,  'Approved', '2026-03-20', 'Family holiday'),
    (2,  'Sick',     '2026-02-10', '2026-02-11', 2,  'Approved', '2026-02-10', 'Flu'),
    (4,  'Annual',   '2026-05-19', '2026-05-28', 8,  'Approved', '2026-05-01', 'Annual vacation'),
    (7,  'Parental', '2026-03-01', '2026-05-30', 65, 'Approved', '2026-01-15', 'Parental leave – newborn'),
    (9,  'Sick',     '2026-01-20', '2026-01-22', 3,  'Approved', '2026-01-20', NULL),
    (11, 'Annual',   '2026-06-23', '2026-07-04', 10, 'Pending',  '2026-06-09', 'Summer break'),
    (3,  'Annual',   '2026-08-03', '2026-08-07', 5,  'Pending',  '2026-07-14', NULL),
    (12, 'Sick',     '2026-04-15', '2026-04-15', 1,  'Approved', '2026-04-15', NULL)
ON CONFLICT DO NOTHING;

-- ── Seed: Performance Reviews (2025) ─────────────────────────

INSERT INTO performance_reviews (employee_id, review_year, rating, bonus_eligible, reviewer_notes) VALUES
    (1,  2025, 'Outstanding',           TRUE,  'Delivered the vector search feature ahead of schedule.'),
    (2,  2025, 'Exceeds Expectations',  TRUE,  'Excellent API design and mentoring of junior devs.'),
    (3,  2025, 'Meets Expectations',    FALSE, 'Good work on UI components; room to grow in testing.'),
    (4,  2025, 'Exceeds Expectations',  TRUE,  'CI/CD pipeline revamp significantly reduced deploy time.'),
    (5,  2025, 'Outstanding',           TRUE,  'Led successful company-wide policy rollout.'),
    (6,  2025, 'Meets Expectations',    FALSE, 'Solid onboarding coordination. Still in early tenure.'),
    (7,  2025, 'Exceeds Expectations',  TRUE,  'Shipped 3 major product features on time.'),
    (8,  2025, 'Meets Expectations',    FALSE, 'Strong design work; needs to improve stakeholder comms.'),
    (9,  2025, 'Outstanding',           TRUE,  'Exceeded sales targets by 22%.'),
    (10, 2025, 'Meets Expectations',    FALSE, 'Promising first year; developing pipeline skills.'),
    (11, 2025, 'Exceeds Expectations',  TRUE,  'Clean audit results and strong budget management.'),
    (12, 2025, 'Meets Expectations',    FALSE, 'Accurate reporting; could automate more reconciliation tasks.'),
    (13, 2025, 'Meets Expectations',    FALSE, 'Good campaign execution; learning SEO tools.'),
    (14, 2025, 'Meets Expectations',    FALSE, 'Quality content output for a part-time contractor.')
ON CONFLICT DO NOTHING;

-- ── Seed: Benefits Enrolment ─────────────────────────────────

INSERT INTO benefits_enrolment (employee_id, health_insurance, retirement_contribution, professional_dev_allowance) VALUES
    (1,  TRUE, TRUE,  2000.00),
    (2,  TRUE, TRUE,  1500.00),
    (3,  TRUE, TRUE,  1500.00),
    (4,  TRUE, TRUE,  1500.00),
    (5,  TRUE, TRUE,  2000.00),
    (6,  TRUE, TRUE,  1000.00),
    (7,  TRUE, TRUE,  2000.00),
    (8,  TRUE, TRUE,  1500.00),
    (9,  TRUE, TRUE,  1500.00),
    (10, TRUE, TRUE,  1000.00),
    (11, TRUE, TRUE,  2000.00),
    (12, TRUE, TRUE,  1500.00),
    (13, TRUE, TRUE,  1500.00),
    (14, TRUE, FALSE,  500.00),
    (15, TRUE, TRUE,  1000.00)
ON CONFLICT DO NOTHING;