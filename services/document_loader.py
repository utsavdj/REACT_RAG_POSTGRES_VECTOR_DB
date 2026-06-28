# services/document_loader.py
# Document loading and text-splitting utilities.

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from langchain_text_splitters import RecursiveCharacterTextSplitter

from .constants import COLLECTION_NAME
from .llm import get_embeddings
from .vector_store import ensure_hnsw_index, make_engine

try:
    from langchain_postgres.vectorstores import PGVector
except ImportError:
    PGVector = None  # type: ignore

UPLOADS_DIR = Path(__file__).parent.parent / "uploads"


def load_document(file_path: str, file_name: str) -> list:
    """Load a single document using the appropriate LangChain loader."""
    suffix = Path(file_name).suffix.lower()

    if suffix == ".pdf":
        from langchain_community.document_loaders import PyPDFLoader  # type: ignore
        return PyPDFLoader(file_path).load()
    if suffix == ".txt":
        from langchain_community.document_loaders import TextLoader  # type: ignore
        return TextLoader(file_path, encoding="utf-8").load()
    if suffix in (".docx", ".doc"):
        from langchain_community.document_loaders import Docx2txtLoader  # type: ignore
        return Docx2txtLoader(file_path).load()
    raise ValueError(f"Unsupported file type: {suffix!r}")


def ingest_documents(
    uploaded_files: list,
    github_token: str,
    connection_string: str,
) -> Tuple[int, List[str]]:
    """Process uploaded file objects and store chunks in pgvector.

    Each item in *uploaded_files* must expose a `.name` attribute and a
    `.read()` method that returns raw bytes (compatible with both FastAPI
    UploadFile adapters and Streamlit file objects).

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

    all_chunks: list = []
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
        from langchain_postgres.vectorstores import PGVector as _PGVector  # type: ignore

        engine = make_engine(connection_string)
        try:
            store = _PGVector(
                embeddings=get_embeddings(github_token),
                collection_name=COLLECTION_NAME,
                connection=engine,
                use_jsonb=True,
            )
            store.add_documents(all_chunks)
        finally:
            engine.dispose()

        ensure_hnsw_index(connection_string)

    return len(all_chunks), processed_names
