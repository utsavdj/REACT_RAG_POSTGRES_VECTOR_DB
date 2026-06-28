# services/vector_store.py
# PGVector store factory and HNSW index management.

from __future__ import annotations

from langchain_postgres.vectorstores import PGVector
from sqlalchemy import create_engine

from .constants import COLLECTION_NAME, GITHUB_MODELS_ENDPOINT
from .llm import get_embeddings


def make_engine(connection_string: str):
    """Return a SQLAlchemy engine for the given connection string."""
    return create_engine(connection_string)


def get_vector_store(github_token: str, connection_string: str) -> PGVector:
    """Return a PGVector store backed by a SQLAlchemy engine.

    The table/collection is created automatically on first use.
    """
    embeddings = get_embeddings(github_token)
    return PGVector(
        embeddings=embeddings,
        collection_name=COLLECTION_NAME,
        connection=make_engine(connection_string),
        use_jsonb=True,
    )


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
        row = conn.execute(
            "SELECT vector_dims(embedding) FROM langchain_pg_embedding "
            "WHERE embedding IS NOT NULL LIMIT 1"
        ).fetchone()
        if row is None:
            return  # No embeddings stored yet

        dim = row[0]
        conn.execute(
            f"ALTER TABLE langchain_pg_embedding "
            f"ALTER COLUMN embedding TYPE vector({dim})"
        )
        conn.execute("""
            CREATE INDEX IF NOT EXISTS langchain_pg_embedding_hnsw_idx
            ON langchain_pg_embedding
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
        """)
