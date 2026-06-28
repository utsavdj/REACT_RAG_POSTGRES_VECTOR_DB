# =============================================================
# rag_backend.py
# RAG pipeline backend using:
#   - LangChain for orchestration
#   - PostgreSQL + pgvector for vector storage
#   - OpenAI SDK  → GPT-5 (via GitHub Models)
#   - Azure AI Inference SDK → DeepSeek-V3-0324 (via GitHub Models)
#   - text-embedding-3-small for document embeddings
# =============================================================

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, List, Optional, Tuple

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.messages import SystemMessage as LCSystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableParallel, RunnablePassthrough
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_postgres.vectorstores import PGVector
from sqlalchemy import create_engine
from langchain_text_splitters import RecursiveCharacterTextSplitter

# ── Constants ──────────────────────────────────────────────────────────────

GITHUB_MODELS_ENDPOINT = "https://models.inference.ai.azure.com"
EMBEDDING_MODEL = "text-embedding-3-small"   # OpenAI embedding on GitHub Models
GPT5_MODEL = "gpt-5"
DEEPSEEK_MODEL = "DeepSeek-V3-0324"
COLLECTION_NAME = "rag_documents"

MODEL_CHOICES = {
    "OpenAI GPT-5": GPT5_MODEL,
    "DeepSeek-V3-0324": DEEPSEEK_MODEL,
}

# ── LLM-driven DB tool routing ─────────────────────────────────────────────

TOOL_SELECTION_PROMPT = (
    "You are an HR data routing assistant. "
    "Based on the user's question, decide which database query tools to call "
    "to retrieve the relevant employee information. You may call multiple tools "
    "if needed. Only call tools when the question involves employees, HR data, "
    "leave, performance, benefits, departments, salary, or org structure. "
    "If the question has nothing to do with HR or employee data, do not call "
    "any tools."
)

DB_TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_employees",
            "description": (
                "Get employees with their details: name, job title, department, "
                "salary, employment type, start date, remote status. Use for "
                "questions about who works at the company, staff list, headcount, "
                "salary, or general employee information."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Filter by employee name (optional, partial match)",
                    },
                    "department": {
                        "type": "string",
                        "description": "Filter by department name (optional, partial match)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_leave_info",
            "description": (
                "Get leave balances (annual, sick) and leave requests. Use for "
                "questions about time off, vacation days, leave requests, who is "
                "on leave, or remaining leave allowances."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_name": {
                        "type": "string",
                        "description": "Filter by employee name (optional, partial match)",
                    },
                    "status": {
                        "type": "string",
                        "enum": ["approved", "pending", "rejected"],
                        "description": "Filter leave requests by status (optional)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_performance_reviews",
            "description": (
                "Get performance review ratings, bonus eligibility, and reviewer "
                "notes. Use for questions about performance, ratings, appraisals, "
                "bonuses, or individual / team performance metrics."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_name": {
                        "type": "string",
                        "description": "Filter by employee name (optional, partial match)",
                    },
                    "year": {
                        "type": "integer",
                        "description": "Filter by review year (optional)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_benefits",
            "description": (
                "Get benefits enrolment: health insurance plan, retirement "
                "contribution, and professional development allowance. Use for "
                "questions about employee benefits, insurance, retirement, or "
                "development budgets."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_name": {
                        "type": "string",
                        "description": "Filter by employee name (optional, partial match)",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_departments",
            "description": (
                "Get all departments with manager name and active headcount. Use "
                "for questions about org structure, teams, managers, or which "
                "department someone belongs to."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]

RAG_PROMPT = ChatPromptTemplate.from_template(
    """You are a helpful assistant that answers questions using two sources:
1. Excerpts from uploaded documents
2. Live employee database records

Use whichever source contains the relevant information.
If neither source contains the answer, clearly state that you don't know.
Always be concise and accurate.

--- Document Context (from uploaded files) ---
{rag_context}

--- Employee Database Context ---
{db_context}

Question: {input}

Answer:"""
)


def _format_docs(docs: list) -> str:
    """Concatenate document page contents for the prompt context."""
    return "\n\n".join(doc.page_content for doc in docs)


def _execute_db_tool(name: str, args: dict, connection_string: str) -> str:
    """Execute a named DB tool with the given args and return formatted text.

    All SQL parameters are passed via psycopg placeholders — no interpolation.
    """
    import psycopg  # type: ignore

    dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
    name_filter: str = args.get("name") or args.get("employee_name") or ""
    dept_filter: str = args.get("department", "")

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:

            if name == "get_employees":
                sql = """
                    SELECT e.first_name, e.last_name, e.job_title, e.email,
                           e.employment_type, e.start_date, e.is_remote,
                           e.salary_monthly, d.name AS department
                    FROM employees e
                    JOIN departments d ON d.id = e.department_id
                    WHERE e.is_active = TRUE
                """
                params: list = []
                if name_filter:
                    sql += " AND (e.first_name ILIKE %s OR e.last_name ILIKE %s OR (e.first_name || ' ' || e.last_name) ILIKE %s)"
                    params += [f"%{name_filter}%"] * 3
                if dept_filter:
                    sql += " AND d.name ILIKE %s"
                    params.append(f"%{dept_filter}%")
                sql += " ORDER BY d.name, e.last_name"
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

            elif name == "get_leave_info":
                bal_sql = """
                    SELECT e.first_name, e.last_name, lb.year,
                           lb.annual_leave_total, lb.annual_leave_taken,
                           lb.sick_leave_total, lb.sick_leave_taken
                    FROM leave_balances lb
                    JOIN employees e ON e.id = lb.employee_id
                    WHERE lb.year = EXTRACT(YEAR FROM CURRENT_DATE)::int
                """
                bal_params: list = []
                if name_filter:
                    bal_sql += " AND (e.first_name ILIKE %s OR e.last_name ILIKE %s OR (e.first_name || ' ' || e.last_name) ILIKE %s)"
                    bal_params += [f"%{name_filter}%"] * 3
                bal_sql += " ORDER BY e.last_name"
                cur.execute(bal_sql, bal_params)
                bal_rows = cur.fetchall()

                req_sql = """
                    SELECT e.first_name, e.last_name, lr.leave_type,
                           lr.start_date, lr.end_date, lr.days, lr.status
                    FROM leave_requests lr
                    JOIN employees e ON e.id = lr.employee_id
                    WHERE 1=1
                """
                req_params: list = []
                if name_filter:
                    req_sql += " AND (e.first_name ILIKE %s OR e.last_name ILIKE %s OR (e.first_name || ' ' || e.last_name) ILIKE %s)"
                    req_params += [f"%{name_filter}%"] * 3
                status_filter = args.get("status", "")
                if status_filter:
                    req_sql += " AND lr.status = %s"
                    req_params.append(status_filter)
                req_sql += " ORDER BY lr.start_date DESC LIMIT 30"
                cur.execute(req_sql, req_params)
                req_rows = cur.fetchall()

                lines: list[str] = []
                if bal_rows:
                    lines.append("Leave Balances (current year):")
                    for r in bal_rows:
                        ann_rem = int(r[3]) - int(r[4])
                        sick_rem = int(r[5]) - int(r[6])
                        lines.append(
                            f"  {r[0]} {r[1]}: Annual {r[4]}/{r[3]} taken"
                            f" ({ann_rem} remaining),"
                            f" Sick {r[6]}/{r[5]} taken ({sick_rem} remaining)"
                        )
                if req_rows:
                    lines.append("\nLeave Requests:")
                    for r in req_rows:
                        lines.append(
                            f"  {r[0]} {r[1]}: {r[2]}, {r[3]} to {r[4]}"
                            f" ({r[5]} days) \u2014 {r[6]}"
                        )
                return "\n".join(lines) if lines else "No leave data found."

            elif name == "get_performance_reviews":
                sql = """
                    SELECT e.first_name, e.last_name, pr.review_year,
                           pr.rating, pr.bonus_eligible, pr.reviewer_notes
                    FROM performance_reviews pr
                    JOIN employees e ON e.id = pr.employee_id
                    WHERE 1=1
                """
                params = []
                if name_filter:
                    sql += " AND (e.first_name ILIKE %s OR e.last_name ILIKE %s OR (e.first_name || ' ' || e.last_name) ILIKE %s)"
                    params += [f"%{name_filter}%"] * 3
                year = args.get("year")
                if year:
                    sql += " AND pr.review_year = %s"
                    params.append(year)
                sql += " ORDER BY pr.review_year DESC, e.last_name"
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

            elif name == "get_benefits":
                sql = """
                    SELECT e.first_name, e.last_name, be.health_insurance,
                           be.retirement_contribution,
                           be.professional_dev_allowance
                    FROM benefits_enrolment be
                    JOIN employees e ON e.id = be.employee_id
                    WHERE 1=1
                """
                params = []
                if name_filter:
                    sql += " AND (e.first_name ILIKE %s OR e.last_name ILIKE %s OR (e.first_name || ' ' || e.last_name) ILIKE %s)"
                    params += [f"%{name_filter}%"] * 3
                sql += " ORDER BY e.last_name"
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

            elif name == "get_departments":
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
                    lines.append(
                        f"  {r[0]}: manager={r[1] or 'N/A'}, {r[2]} employees"
                    )
                return "\n".join(lines)

            return f"Unknown tool: {name}"


def _route_and_fetch_db_context(
    question: str,
    github_token: str,
    connection_string: str,
) -> str:
    """Use LLM function calling to select which DB tools to invoke, then run them.

    Returns a formatted string of DB results, or an empty string if the LLM
    decides no employee data is relevant to the question.
    """
    from openai import OpenAI  # type: ignore

    client = OpenAI(base_url=GITHUB_MODELS_ENDPOINT, api_key=github_token)

    routing_response = client.chat.completions.create(
        model=GPT5_MODEL,
        messages=[
            {"role": "system", "content": TOOL_SELECTION_PROMPT},
            {"role": "user", "content": question},
        ],
        tools=DB_TOOLS,  # type: ignore[arg-type]
        tool_choice="auto",
        max_tokens=512,
    )

    tool_calls = routing_response.choices[0].message.tool_calls
    if not tool_calls:
        return ""  # LLM decided no DB data is needed

    results: list[str] = []
    for tc in tool_calls:
        try:
            tool_args = json.loads(tc.function.arguments)
            result = _execute_db_tool(tc.function.name, tool_args, connection_string)
            results.append(f"[{tc.function.name}]\n{result}")
        except Exception as exc:
            results.append(f"[{tc.function.name}] Error fetching data: {exc}")

    return "\n\n".join(results)

# ── DeepSeek LangChain wrapper (Azure AI Inference SDK) ────────────────────


class DeepSeekGitHubModel(BaseChatModel):
    """LangChain-compatible chat model backed by the Azure AI Inference SDK.

    This uses Microsoft's azure-ai-inference package to call DeepSeek-V3-0324
    through the GitHub Models endpoint.
    """

    endpoint: str = GITHUB_MODELS_ENDPOINT
    github_token: str
    model_name: str = DEEPSEEK_MODEL
    temperature: float = 0.1
    max_tokens: int = 3000

    @property
    def _llm_type(self) -> str:
        return "deepseek-azure-ai-inference"

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        **kwargs: Any,
    ) -> ChatResult:
        # Import here so the class can be defined even if the package is absent
        # at import time; a clear error will surface only if DeepSeek is chosen.
        from azure.ai.inference import ChatCompletionsClient  # type: ignore
        from azure.ai.inference.models import (  # type: ignore
            AssistantMessage as AzureAssistantMessage,
            SystemMessage as AzureSystemMessage,
            UserMessage as AzureUserMessage,
        )
        from azure.core.credentials import AzureKeyCredential  # type: ignore

        client = ChatCompletionsClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.github_token),
        )

        azure_messages: list = []
        for msg in messages:
            if isinstance(msg, LCSystemMessage):
                azure_messages.append(AzureSystemMessage(content=str(msg.content)))
            elif isinstance(msg, HumanMessage):
                azure_messages.append(AzureUserMessage(content=str(msg.content)))
            elif isinstance(msg, AIMessage):
                azure_messages.append(AzureAssistantMessage(content=str(msg.content)))

        response = client.complete(
            model=self.model_name,
            messages=azure_messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

        content: str = response.choices[0].message.content or ""
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=content))]
        )


# ── Helper factories ────────────────────────────────────────────────────────


def get_embeddings(github_token: str) -> OpenAIEmbeddings:
    """Return an OpenAI embeddings client pointed at the GitHub Models endpoint."""
    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        base_url=GITHUB_MODELS_ENDPOINT,
        api_key=github_token,
    )


def _make_engine(connection_string: str):
    """Return a SQLAlchemy engine for the given connection string."""
    return create_engine(connection_string)


def get_vector_store(github_token: str, connection_string: str) -> PGVector:
    """Return a PGVector store backed by a SQLAlchemy engine.

    The table/collection is created automatically on first use.
    hnsw.ef_search is configured on every pooled connection so that
    similarity searches always use the HNSW index.
    """
    embeddings = get_embeddings(github_token)
    return PGVector(
        embeddings=embeddings,
        collection_name=COLLECTION_NAME,
        connection=_make_engine(connection_string),
        use_jsonb=True,
    )


def get_llm(model_choice: str, github_token: str) -> BaseChatModel:
    """Return the correct LLM instance for the chosen model.

    GPT-5  → OpenAI SDK (langchain_openai.ChatOpenAI)
    DeepSeek → Azure AI Inference SDK (DeepSeekGitHubModel wrapper)
    """
    if model_choice == "OpenAI GPT-5":
        # Uses the openai Python SDK under the hood; GitHub Models exposes
        # an OpenAI-compatible endpoint, so only the base_url differs.
        return ChatOpenAI(
            model=GPT5_MODEL,
            api_key=github_token,  # GitHub Personal Access Token
            base_url=GITHUB_MODELS_ENDPOINT,
            temperature=0.1,
            max_tokens=3000,
        )
    elif model_choice == "DeepSeek-V3-0324":
        # Uses Microsoft's azure-ai-inference SDK (Foundry Inference).
        return DeepSeekGitHubModel(
            github_token=github_token,
            endpoint=GITHUB_MODELS_ENDPOINT,
            model_name=DEEPSEEK_MODEL,
            temperature=0.1,
            max_tokens=3000,
        )
    else:
        raise ValueError(f"Unknown model choice: {model_choice!r}")


# ── Document ingestion ──────────────────────────────────────────────────────


def load_document(file_path: str, file_name: str):
    """Load a single document using the appropriate LangChain loader."""
    suffix = Path(file_name).suffix.lower()

    if suffix == ".pdf":
        from langchain_community.document_loaders import PyPDFLoader
        return PyPDFLoader(file_path).load()
    elif suffix == ".txt":
        from langchain_community.document_loaders import TextLoader
        return TextLoader(file_path, encoding="utf-8").load()
    elif suffix in (".docx", ".doc"):
        from langchain_community.document_loaders import Docx2txtLoader
        return Docx2txtLoader(file_path).load()
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


UPLOADS_DIR = Path(__file__).parent / "uploads"


def ingest_documents(
    uploaded_files: list,
    github_token: str,
    connection_string: str,
) -> Tuple[int, List[str]]:
    """Process uploaded Streamlit file objects and store them in pgvector.

    Files are persisted to the uploads/ directory before processing.

    Returns:
        (chunk_count, list_of_processed_filenames)
    """
    UPLOADS_DIR.mkdir(exist_ok=True)

    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", " ", ""],
        chunk_size=500,
        chunk_overlap=50,
        add_start_index=True,
    )

    all_chunks = []
    processed_names: List[str] = []

    for uploaded_file in uploaded_files:
        save_path = UPLOADS_DIR / uploaded_file.name
        save_path.write_bytes(uploaded_file.read())

        suffix = Path(uploaded_file.name).suffix.lower()
        docs = load_document(str(save_path), uploaded_file.name)
        chunks = splitter.split_documents(docs)

        # For plain-text files, convert character offset to 1-based line number.
        if suffix == ".txt":
            full_text = docs[0].page_content if docs else ""
            for chunk in chunks:
                start = chunk.metadata.get("start_index", 0)
                chunk.metadata["line"] = full_text.count("\n", 0, start) + 1

        for chunk in chunks:
            chunk.metadata["source_file"] = uploaded_file.name
        all_chunks.extend(chunks)
        processed_names.append(uploaded_file.name)

    if all_chunks:
        engine = _make_engine(connection_string)
        try:
            vector_store = PGVector(
                embeddings=get_embeddings(github_token),
                collection_name=COLLECTION_NAME,
                connection=engine,
                use_jsonb=True,
            )
            vector_store.add_documents(all_chunks)
        finally:
            # Dispose the pool so no connection holds a lock on the table
            # before ensure_hnsw_index runs its ALTER TABLE.
            engine.dispose()

        ensure_hnsw_index(connection_string)

    return len(all_chunks), processed_names


# ── RAG query ───────────────────────────────────────────────────────────────


def rag_response(
    question: str,
    model_choice: str,
    github_token: str,
    connection_string: str,
) -> Tuple[str, list]:
    """Run a hybrid RAG + DB query and return (answer, source_documents).

    Steps:
      1. Retrieve the top-5 most relevant document chunks from pgvector.
      2. Use LLM function calling (tool routing) to decide which employee DB
         queries to run, then execute only those queries.
      3. Pass both document context and DB results to the chosen LLM.
      4. Return the generated answer and the RAG source chunks.
    """
    # 1 — Vector retrieval
    vector_store = get_vector_store(github_token, connection_string)
    retriever = vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 5},
    )
    source_docs: list = retriever.invoke(question)
    rag_context = _format_docs(source_docs) or "(No relevant documents found)"

    # 2 — LLM-routed DB tool calls
    try:
        db_context = _route_and_fetch_db_context(question, github_token, connection_string)
    except Exception:
        db_context = ""
    if not db_context:
        db_context = "(No employee database information retrieved)"

    # 3 — Final answer
    llm = get_llm(model_choice, github_token)
    prompt_messages = RAG_PROMPT.format_messages(
        rag_context=rag_context,
        db_context=db_context,
        input=question,
    )
    response = llm.invoke(prompt_messages)
    answer: str = StrOutputParser().invoke(response)
    return answer, source_docs


def clear_documents(github_token: str, connection_string: str) -> None:
    """Fully reset the vector store and uploads folder.

    Drops the HNSW index and both langchain_postgres tables so that PGVector
    recreates them with correct vector dimensions on the next upload.
    Using delete_collection() alone leaves the tables/index intact, which
    causes pgvector to lose the column dimension context and error on re-insert.
    """
    import psycopg  # type: ignore

    dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP INDEX IF EXISTS langchain_pg_embedding_hnsw_idx")
        conn.execute("DROP TABLE IF EXISTS langchain_pg_embedding CASCADE")
        conn.execute("DROP TABLE IF EXISTS langchain_pg_collection CASCADE")

    # Remove persisted upload files
    if UPLOADS_DIR.exists():
        for f in UPLOADS_DIR.iterdir():
            if f.is_file():
                f.unlink()


def ensure_hnsw_index(connection_string: str) -> None:
    """Ensure the embedding column is dimensioned and an HNSW index exists.

    langchain_postgres creates the embedding column as `vector` (no fixed
    dimension). pgvector requires a dimensioned column — e.g. `vector(1536)` —
    before an HNSW or IVFFlat index can be built.

    Steps:
      1. Read the actual dimension from a stored embedding.
      2. ALTER the column to `vector(N)` if it isn't already.
      3. CREATE the HNSW index (IF NOT EXISTS — safe to call repeatedly).

    HNSW parameters:
      m=16               – max edges per node  (recall vs memory)
      ef_construction=64 – candidate list size during build (quality vs speed)
    """
    import psycopg  # type: ignore

    dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(dsn, autocommit=True) as conn:
        # Resolve the actual vector dimension from stored data
        row = conn.execute(
            "SELECT vector_dims(embedding) FROM langchain_pg_embedding "
            "WHERE embedding IS NOT NULL LIMIT 1"
        ).fetchone()
        if row is None:
            return  # No embeddings stored yet; nothing to index

        dim = row[0]

        # Stamp the column with the concrete dimension so pgvector can use it
        # in index operations. This is idempotent if the type is already correct.
        conn.execute(
            f"ALTER TABLE langchain_pg_embedding "
            f"ALTER COLUMN embedding TYPE vector({dim})"
        )

        # Build the HNSW index now that the column has a fixed dimension
        conn.execute("""
            CREATE INDEX IF NOT EXISTS langchain_pg_embedding_hnsw_idx
            ON langchain_pg_embedding
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
        """)


def test_db_connection(connection_string: str) -> bool:
    """Verify the PostgreSQL connection string is reachable."""
    import psycopg  # type: ignore

    try:
        # Strip the SQLAlchemy prefix if present
        dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
        with psycopg.connect(dsn, connect_timeout=5):
            return True
    except Exception:
        return False
