"""FastAPI server for the RAG pipeline.

Exposes HTTP endpoints consumed by the React frontend.
All RAG logic is delegated to rag_backend.py.

Run:
    uvicorn api:app --reload --port 8000
"""
from __future__ import annotations

from typing import Annotated, Literal, Optional

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import services.rag as rag
from services.db_queries import (
    query_benefits,
    query_departments,
    query_employees,
    query_leave,
    query_performance,
)
from services.llm import validate_github_token

app = FastAPI(title="RAG API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response models ──────────────────────────────────────────────


class ConnectRequest(BaseModel):
    connection_string: str


class ValidateTokenRequest(BaseModel):
    github_token: str


class QueryRequest(BaseModel):
    question: str
    model_choice: str
    github_token: str
    connection_string: str


class ClearRequest(BaseModel):
    github_token: str
    connection_string: str


# ── Internal helpers ───────────────────────────────────────────────────────


def _dsn(connection_string: str) -> str:
    """Normalise a connection string for psycopg (strips the +psycopg driver tag)."""
    return connection_string.replace("postgresql+psycopg://", "postgresql://")


class _FileAdapter:
    """Adapts a FastAPI UploadFile's data to the interface rag_backend expects
    (attributes: .name, method: .read() → bytes)."""

    def __init__(self, name: str, content: bytes) -> None:
        self.name = name
        self._content = content

    def read(self) -> bytes:
        return self._content


# ── Endpoints ──────────────────────────────────────────────────────────────


@app.post("/api/connect")
def connect(req: ConnectRequest):
    ok = rag.test_db_connection(req.connection_string)
    return {"ok": ok}


@app.post("/api/validate-token")
def validate_token(req: ValidateTokenRequest):
    ok = validate_github_token(req.github_token)
    return {"ok": ok}


@app.post("/api/upload")
async def upload(
    files: list[UploadFile],
    github_token: Annotated[str, Form()],
    connection_string: Annotated[str, Form()],
):
    adapted: list[_FileAdapter] = []
    for f in files:
        content = await f.read()
        adapted.append(_FileAdapter(name=f.filename or "upload", content=content))

    try:
        chunk_count, processed_names = rag.ingest_documents(
            uploaded_files=adapted,
            github_token=github_token,
            connection_string=connection_string,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"chunk_count": chunk_count, "processed_files": processed_names}


@app.post("/api/query")
def query(req: QueryRequest):
    try:
        answer, sources = rag.rag_response(
            question=req.question,
            model_choice=req.model_choice,
            github_token=req.github_token,
            connection_string=req.connection_string,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    source_list = [
        {
            "file": doc.metadata.get("source_file", ""),
            "page": doc.metadata.get("page", ""),
            "line": doc.metadata.get("line", ""),
        }
        for doc in sources
    ]
    return {"answer": answer, "sources": source_list}


@app.post("/api/clear")
def clear(req: ClearRequest):
    try:
        rag.clear_documents(
            github_token=req.github_token,
            connection_string=req.connection_string,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"ok": True}


# ── Employee DB read-only endpoints ────────────────────────────────────────


class DBRequest(BaseModel):
    connection_string: str


class EmployeeQueryRequest(BaseModel):
    connection_string: str
    name: Optional[str] = Field(
        None,
        description=(
            "Filter by employee first or last name (partial match). "
            "Leave empty to return all employees."
        ),
    )
    department: Optional[str] = Field(
        None,
        description=(
            "Filter by department name such as Engineering, HR, Sales, Finance, "
            "Product, or Marketing (partial match). Leave empty for all departments."
        ),
    )


class LeaveQueryRequest(BaseModel):
    connection_string: str
    employee_name: Optional[str] = Field(
        None,
        description=(
            "Filter by employee name (partial match). "
            "Leave empty to return leave data for all employees."
        ),
    )
    status: Optional[Literal["approved", "pending", "rejected"]] = Field(
        None,
        description=(
            "Filter leave requests by approval status: approved, pending, or "
            "rejected. Leave empty to include requests of every status."
        ),
    )


class PerformanceQueryRequest(BaseModel):
    connection_string: str
    employee_name: Optional[str] = Field(
        None,
        description=(
            "Filter by employee name (partial match). "
            "Leave empty to return reviews for all employees."
        ),
    )
    year: Optional[int] = Field(
        None,
        description=(
            "Filter by performance review year e.g. 2025. "
            "Leave empty to include all years."
        ),
    )


class BenefitsQueryRequest(BaseModel):
    connection_string: str
    employee_name: Optional[str] = Field(
        None,
        description=(
            "Filter by employee name (partial match). "
            "Leave empty to return benefits for all employees."
        ),
    )


@app.post("/api/employees")
def list_employees(req: EmployeeQueryRequest):
    """Retrieve active employees with their name, job title, department, salary,
    employment type, start date, and remote status.

    Use for questions about who works at the company, staff lists, headcount,
    salary ranges, or general employee information.
    Supports optional filtering by employee name or department.
    """
    try:
        return {"data": query_employees(
            _dsn(req.connection_string),
            name=req.name or "",
            department=req.department or "",
        )}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/employees/leave")
def employees_leave(req: LeaveQueryRequest):
    """Retrieve annual and sick leave balances and leave requests for employees.

    Use for questions about time off, vacation days, leave requests, who is on
    leave, remaining leave allowances, who has or has not exceeded their annual
    leave entitlement, how many leave days have been taken, or any leave balance
    comparisons.
    Supports optional filtering by employee name and request status.
    """
    try:
        return {"data": query_leave(
            _dsn(req.connection_string),
            employee_name=req.employee_name or "",
            status=req.status or "",
        )}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/employees/performance")
def employees_performance(req: PerformanceQueryRequest):
    """Retrieve performance review ratings, bonus eligibility, and reviewer notes.

    Use for questions about employee performance, ratings, appraisals, bonuses,
    or individual and team performance metrics.
    Supports optional filtering by employee name and review year.
    """
    try:
        return {"data": query_performance(
            _dsn(req.connection_string),
            employee_name=req.employee_name or "",
            year=req.year,
        )}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/employees/benefits")
def employees_benefits(req: BenefitsQueryRequest):
    """Retrieve benefits enrolment details: health insurance plan, retirement
    contribution status, and professional development allowance.

    Use for questions about employee benefits, insurance coverage, retirement
    plans, or professional development budgets.
    Supports optional filtering by employee name.
    """
    try:
        return {"data": query_benefits(
            _dsn(req.connection_string),
            employee_name=req.employee_name or "",
        )}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/departments")
def list_departments(req: DBRequest):
    """Retrieve all departments with their manager name and active employee headcount.

    Use for questions about org structure, teams, department managers, or which
    department an employee belongs to.
    """
    try:
        return {"data": query_departments(_dsn(req.connection_string))}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
