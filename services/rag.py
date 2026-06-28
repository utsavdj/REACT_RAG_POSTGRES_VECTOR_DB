# services/rag.py
# RAG orchestration: ingest documents, answer questions, clear the store.
#
# This is the main entry point for the RAG pipeline.  All heavy lifting
# (LLM, vector store, document loading, DB routing) is delegated to the
# other modules in this package.

from __future__ import annotations

from typing import List, Tuple

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from .db_tools import route_and_fetch_db_context
from .document_loader import UPLOADS_DIR, ingest_documents  # re-export
from .llm import get_llm
from .vector_store import get_vector_store, make_engine

# ── Prompt ────────────────────────────────────────────────────────────────

RAG_PROMPT = ChatPromptTemplate.from_template(
    """You are a helpful assistant that answers questions using two sources:
1. Excerpts from uploaded documents
2. Live employee database query results

Use whichever source contains the relevant information.
If neither source contains the answer, clearly state that you don't know.
Always be concise and accurate.

--- Document Context (from uploaded files) ---
{rag_context}

--- Employee Database Results ---
{db_context}

Question: {input}

Answer:"""
)

# ── Helpers ───────────────────────────────────────────────────────────────


def _format_docs(docs: list) -> str:
    return "\n\n".join(doc.page_content for doc in docs)


# ── Public API ────────────────────────────────────────────────────────────


def rag_response(
    question: str,
    model_choice: str,
    github_token: str,
    connection_string: str,
) -> Tuple[str, list]:
    """Run a hybrid RAG + DB query and return (answer, source_documents).

    Steps:
      1. Retrieve the top-5 most relevant document chunks from pgvector.
      2. Use LLM function calling to decide which employee DB queries to run,
         then execute only those queries.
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

    # 2 — Text-to-SQL DB query
    try:
        db_context = route_and_fetch_db_context(question, github_token, connection_string, model_choice)
    except Exception as exc:
        import sys
        print(f"[db_query error] {exc}", file=sys.stderr)
        db_context = f"(Database query error: {exc})"
    if not db_context:
        db_context = "(No relevant employee records found)"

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
    """
    import psycopg  # type: ignore

    dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP INDEX IF EXISTS langchain_pg_embedding_hnsw_idx")
        conn.execute("DROP TABLE IF EXISTS langchain_pg_embedding CASCADE")
        conn.execute("DROP TABLE IF EXISTS langchain_pg_collection CASCADE")

    if UPLOADS_DIR.exists():
        for f in UPLOADS_DIR.iterdir():
            if f.is_file():
                f.unlink()


def test_db_connection(connection_string: str) -> bool:
    """Verify the PostgreSQL connection string is reachable."""
    import psycopg  # type: ignore

    try:
        dsn = connection_string.replace("postgresql+psycopg://", "postgresql://")
        with psycopg.connect(dsn, connect_timeout=5):
            return True
    except Exception:
        return False
