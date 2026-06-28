# services/db_tools.py
# Text-to-SQL DB routing.
#
# Flow:
#   route_and_fetch_db_context()
#     L>> Keyword check (skip non-HR questions)
#           L>> LLM generates a SELECT from the schema + question
#                 L>> Query is safety-checked then executed
#                       L>> Results returned as formatted plain-text

from __future__ import annotations

import re

import psycopg  # type: ignore

from .constants import GITHUB_MODELS_ENDPOINT, GPT5_MODEL

# -- Schema ---------------------------------------------------------------
# Compact schema description given to the LLM for SQL generation.

DB_SCHEMA = """\
PostgreSQL tables (DummyTech HR database):

departments(id, name, manager_id)

employees(id, first_name, last_name, email, phone, department_id,
          job_title, employment_type, start_date, probation_end_date,
          salary_monthly, is_remote, is_active)
  employment_type: 'Full-Time' | 'Part-Time' | 'Contract'

leave_balances(id, employee_id, year,
               annual_leave_total, annual_leave_taken,
               sick_leave_total, sick_leave_taken)
  Current year: WHERE lb.year = EXTRACT(YEAR FROM CURRENT_DATE)::int

leave_requests(id, employee_id, leave_type, start_date, end_date,
               days, status, submitted_on, notes)
  leave_type: 'Annual' | 'Sick' | 'Parental' | 'Unpaid'
  status:     'Pending' | 'Approved' | 'Rejected'

performance_reviews(id, employee_id, review_year, rating, bonus_eligible, reviewer_notes)
  rating: 'Outstanding' | 'Exceeds Expectations' | 'Meets Expectations' | 'Needs Improvement'

benefits_enrolment(id, employee_id, health_insurance,
                   retirement_contribution, professional_dev_allowance)

Foreign keys:
  employees.department_id         -> departments.id
  leave_balances.employee_id      -> employees.id
  leave_requests.employee_id      -> employees.id
  performance_reviews.employee_id -> employees.id
  benefits_enrolment.employee_id  -> employees.id
  departments.manager_id          -> employees.id
"""

# -- Prompts --------------------------------------------------------------

_SQL_GEN_SYSTEM = (
    "You are a read-only PostgreSQL query generator. "
    "Given a schema and a question, output a single valid SELECT statement "
    "that answers the question. Output ONLY the SQL with no explanation, "
    "no markdown fences, and no trailing semicolon."
)

_SQL_GEN_USER = (
    "Schema:\n{schema}\n\nQuestion: {question}\n\nSQL:"
)

# -- HR keyword guard -----------------------------------------------------

_HR_KEYWORDS = [
    "employee", "staff", "department", "salary", "leave", "vacation",
    "performance", "bonus", "benefit", "insurance", "hire", "team",
    "manager", "review", "remote", "pay", "headcount", "org", "sick",
    "annual", "exceed", "remaining", "entitlement",
]


def _is_hr_question(question: str) -> bool:
    q = question.lower()
    return any(kw in q for kw in _HR_KEYWORDS)


# -- Safety check ---------------------------------------------------------


def _is_safe_sql(sql: str) -> bool:
    """Accept only SELECT / WITH statements; reject stacked queries."""
    cleaned = sql.strip().upper()
    if not (cleaned.startswith("SELECT") or cleaned.startswith("WITH")):
        return False
    # Disallow semicolons anywhere except an optional trailing one
    if ";" in sql.rstrip(";"):
        return False
    return True


# -- Public API -----------------------------------------------------------


def route_and_fetch_db_context(
    question: str,
    github_token: str,
    connection_string: str,
    model: str,
) -> str:
    """Generate a SQL query from the schema + question, execute it, and return
    the results as formatted plain-text for the RAG prompt.

    Returns an empty string for non-HR questions.
    """
    if not _is_hr_question(question):
        return ""

    from openai import OpenAI  # type: ignore

    # 1 -- Generate SQL
    client = OpenAI(base_url=GITHUB_MODELS_ENDPOINT, api_key=github_token)
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _SQL_GEN_SYSTEM},
            {"role": "user", "content": _SQL_GEN_USER.format(
                schema=DB_SCHEMA, question=question,
            )},
        ],
        max_tokens=400,
        temperature=0,
    )
    sql = response.choices[0].message.content or ""
    # Strip markdown fences the model might add anyway
    sql = re.sub(r"^```(?:sql)?\s*", "", sql.strip(), flags=re.IGNORECASE)
    sql = re.sub(r"\s*```$", "", sql).rstrip(";")

    # 2 -- Safety gate
    if not _is_safe_sql(sql):
        return ""

    # 3 -- Execute against PostgreSQL in a read-only transaction
    dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
    try:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SET LOCAL default_transaction_read_only = on")
                cur.execute(sql)
                rows = cur.fetchall()
                col_names = [d.name for d in cur.description] if cur.description else []
            conn.rollback()
    except Exception as exc:
        return f"(DB query error: {exc})"

    if not rows:
        return "No matching records found."

    # 4 -- Format as a plain-text table (capped at 50 rows)
    header = " | ".join(col_names)
    sep = "-" * len(header)
    data_lines = [
        " | ".join("NULL" if v is None else str(v) for v in row)
        for row in rows[:50]
    ]
    return "\n".join([header, sep, *data_lines])
