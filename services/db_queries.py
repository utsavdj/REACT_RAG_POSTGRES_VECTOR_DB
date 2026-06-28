# services/db_queries.py
# Pure DB query functions shared by the API endpoints and the LLM routing layer.
#
# Each function opens its own connection, runs a parameterised query, and
# returns a formatted plain-text string ready to hand to the LLM.
# All WHERE-clause values go through psycopg placeholders — no interpolation.

from __future__ import annotations

import psycopg  # type: ignore


def _name_filter_clause() -> str:
    """Return a SQL fragment that filters on first name, last name, or full name."""
    return (
        " AND (e.first_name ILIKE %s"
        " OR e.last_name ILIKE %s"
        " OR (e.first_name || ' ' || e.last_name) ILIKE %s)"
    )


# ── Employees ──────────────────────────────────────────────────────────────


def query_employees(
    dsn: str,
    *,
    name: str = "",
    department: str = "",
) -> str:
    """Return active employees, optionally filtered by name and/or department."""
    sql = """
        SELECT e.first_name, e.last_name, e.job_title, e.email,
               e.employment_type, e.start_date, e.is_remote,
               e.salary_monthly, d.name AS department
        FROM employees e
        JOIN departments d ON d.id = e.department_id
        WHERE e.is_active = TRUE
    """
    params: list = []
    if name:
        sql += _name_filter_clause()
        params += [f"%{name}%"] * 3
    if department:
        sql += " AND d.name ILIKE %s"
        params.append(f"%{department}%")
    sql += " ORDER BY d.name, e.last_name"

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    if not rows:
        return "No matching employees found."
    lines = ["Employees:"]
    for r in rows:
        lines.append(
            f"  {r[0]} {r[1]} | {r[8]} | {r[2]} | {r[3]}"
            f" | {r[4]} | Started: {r[5]} | Remote: {r[6]}"
            f" | ${float(r[7]):,.2f}/mo"
        )
    return "\n".join(lines)


# ── Leave ──────────────────────────────────────────────────────────────────


def query_leave(
    dsn: str,
    *,
    employee_name: str = "",
    status: str = "",
) -> str:
    """Return current-year leave balances and leave requests, optionally filtered."""
    bal_sql = """
        SELECT e.first_name, e.last_name,
               lb.annual_leave_total, lb.annual_leave_taken,
               lb.sick_leave_total,   lb.sick_leave_taken
        FROM leave_balances lb
        JOIN employees e ON e.id = lb.employee_id
        WHERE lb.year = EXTRACT(YEAR FROM CURRENT_DATE)::int
    """
    bal_params: list = []
    if employee_name:
        bal_sql += _name_filter_clause()
        bal_params += [f"%{employee_name}%"] * 3
    bal_sql += " ORDER BY e.last_name"

    req_sql = """
        SELECT e.first_name, e.last_name, lr.leave_type,
               lr.start_date, lr.end_date, lr.days, lr.status
        FROM leave_requests lr
        JOIN employees e ON e.id = lr.employee_id
        WHERE 1=1
    """
    req_params: list = []
    if employee_name:
        req_sql += _name_filter_clause()
        req_params += [f"%{employee_name}%"] * 3
    if status:
        req_sql += " AND LOWER(lr.status) = LOWER(%s)"
        req_params.append(status)
    req_sql += " ORDER BY lr.start_date DESC LIMIT 30"

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(bal_sql, bal_params)
            bal_rows = cur.fetchall()
            cur.execute(req_sql, req_params)
            req_rows = cur.fetchall()

    lines: list[str] = []
    if bal_rows:
        lines.append("Leave Balances (current year):")
        for r in bal_rows:
            ann_rem  = int(r[2]) - int(r[3])
            sick_rem = int(r[4]) - int(r[5])
            lines.append(
                f"  {r[0]} {r[1]}: Annual {r[3]}/{r[2]} taken"
                f" ({ann_rem} remaining),"
                f" Sick {r[5]}/{r[4]} taken ({sick_rem} remaining)"
            )
    if req_rows:
        lines.append("\nLeave Requests:")
        for r in req_rows:
            lines.append(
                f"  {r[0]} {r[1]}: {r[2]}, {r[3]} to {r[4]}"
                f" ({r[5]} days) \u2014 {r[6]}"
            )
    return "\n".join(lines) if lines else "No leave data found."


# ── Performance ────────────────────────────────────────────────────────────


def query_performance(
    dsn: str,
    *,
    employee_name: str = "",
    year: int | None = None,
) -> str:
    """Return performance reviews, optionally filtered by employee name and year."""
    sql = """
        SELECT e.first_name, e.last_name, pr.review_year,
               pr.rating, pr.bonus_eligible, pr.reviewer_notes
        FROM performance_reviews pr
        JOIN employees e ON e.id = pr.employee_id
        WHERE 1=1
    """
    params: list = []
    if employee_name:
        sql += _name_filter_clause()
        params += [f"%{employee_name}%"] * 3
    if year:
        sql += " AND pr.review_year = %s"
        params.append(year)
    sql += " ORDER BY pr.review_year DESC, e.last_name"

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    if not rows:
        return "No performance reviews found."
    lines = ["Performance Reviews:"]
    for r in rows:
        bonus = "bonus eligible" if r[4] else "no bonus"
        lines.append(
            f"  {r[0]} {r[1]} ({r[2]}): {r[3]} | {bonus}"
            f" | {r[5] or 'no notes'}"
        )
    return "\n".join(lines)


# ── Benefits ───────────────────────────────────────────────────────────────


def query_benefits(
    dsn: str,
    *,
    employee_name: str = "",
) -> str:
    """Return benefits enrolment details, optionally filtered by employee name."""
    sql = """
        SELECT e.first_name, e.last_name,
               be.health_insurance, be.retirement_contribution,
               be.professional_dev_allowance
        FROM benefits_enrolment be
        JOIN employees e ON e.id = be.employee_id
        WHERE 1=1
    """
    params: list = []
    if employee_name:
        sql += _name_filter_clause()
        params += [f"%{employee_name}%"] * 3
    sql += " ORDER BY e.last_name"

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    if not rows:
        return "No benefits data found."
    lines = ["Benefits Enrolment:"]
    for r in rows:
        lines.append(
            f"  {r[0]} {r[1]}: Health={r[2]},"
            f" Retirement={r[3]},"
            f" Dev=${float(r[4]):,.2f}"
        )
    return "\n".join(lines)


# ── Departments ────────────────────────────────────────────────────────────


def query_departments(dsn: str) -> str:
    """Return all departments with manager name and active headcount."""
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT d.name,
                       m.first_name || ' ' || m.last_name AS manager,
                       COUNT(e.id) AS headcount
                FROM departments d
                LEFT JOIN employees m ON m.id = d.manager_id
                LEFT JOIN employees e
                       ON e.department_id = d.id AND e.is_active = TRUE
                GROUP BY d.name, manager
                ORDER BY d.name
            """)
            rows = cur.fetchall()

    if not rows:
        return "No departments found."
    lines = ["Departments:"]
    for r in rows:
        lines.append(f"  {r[0]}: manager={r[1] or 'N/A'}, {r[2]} employees")
    return "\n".join(lines)
