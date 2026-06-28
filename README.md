# RAG Pipeline Template

A local Retrieval Augmented Generation (RAG) pipeline for quickly moving ideas into testable builds.

**Stack:** Python (FastAPI) · React (Vite + TypeScript) · PostgreSQL (pgvector) · LangChain  
**Models (via GitHub Models):**
- **OpenAI GPT-5** — called with the [OpenAI Python SDK](https://github.com/openai/openai-python)
- **DeepSeek-V3-0324** — called with the [Microsoft Azure AI Inference SDK](https://pypi.org/project/azure-ai-inference/)

---

## Project Structure

```
RAG Template/
├── api.py                   # FastAPI server — HTTP endpoints for the React frontend
├── rag_backend.py           # LangChain pipeline helpers
├── services/
│   ├── constants.py         # Shared model/collection constants
│   ├── db_queries.py        # Structured SQL queries (employees, benefits, etc.)
│   ├── db_tools.py          # LangChain tool wrappers around db_queries
│   ├── document_loader.py   # File → LangChain Document loaders (PDF, DOCX, TXT)
│   ├── llm.py               # LLM client factories (GPT-5 + DeepSeek via GitHub Models)
│   ├── rag.py               # Ingest & query orchestration
│   └── vector_store.py      # pgvector helpers
├── frontend/                # React + Vite + Tailwind frontend
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Chat.tsx     # Q&A chat page
│   │   │   └── Upload.tsx   # Document upload page
│   │   ├── api/             # Typed API clients (rag.ts, employees.ts)
│   │   └── components/
│   │       └── Sidebar.tsx
│   ├── package.json
│   └── vite.config.ts
├── db/
│   ├── setup.sql            # Enables pgvector extension
│   └── employees.sql        # Sample HR schema + seed data
├── docker-compose.yml       # PostgreSQL 17 + pgvector container (port 54323)
├── Dockerfile               # Custom postgres image with pgvector
├── requirements.txt
└── README.md
```

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.10+ | Tested on 3.11 |
| Node.js 18+ | For the React frontend |
| Docker Desktop | For the PostgreSQL + pgvector container |
| GitHub account | With a Personal Access Token (for GitHub Models) |

---

## Quick Start

### 1. Clone / open the project

```bash
cd "RAG Template"
```

### 2. Start PostgreSQL in Docker

```bash
docker compose up -d
```

This starts a **PostgreSQL 17 + pgvector** container on **port 54323** and automatically runs the scripts in `db/` to enable the `vector` extension and seed the sample HR database.  
Data is persisted in the `./pgdata` bind mount.

Verify the container is healthy:

```bash
docker compose ps
```

To stop (data is preserved):

```bash
docker compose down
```

To wipe all data and start fresh:

```bash
docker compose down -v
```

### 3. Create and activate a Python virtual environment

```bash
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

### 4. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 5. Start the FastAPI backend

```bash
uvicorn api:app --reload --port 8000
```

The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

### 6. Install and start the React frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend will be available at `http://localhost:5173`.

### 7. Connect via the UI

1. Open `http://localhost:5173` in your browser.
2. Enter your **GitHub Personal Access Token** and the **PostgreSQL connection string** (`postgresql+psycopg://postgres:postgres@localhost:54323/ragdb`) in the sidebar.
3. Go to **Upload** to ingest documents (PDF, DOCX, TXT).
4. Go to **Chat** to ask questions against your documents.

### 6. Get a GitHub Personal Access Token

1. Go to the [GitHub Models Platform](https://github.com/marketplace/models).
2. Select any OpenAI model (e.g. GPT-4o) and click **Get developer key**.
3. Navigate to **GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens**.
4. Click **Generate new token**.
5. Under *Permissions*, grant **Read-only** access for **Models**.
6. Copy the generated token — you will paste it into the Streamlit sidebar.

### 7. Run the app

```bash
streamlit run rag_frontend.py
```

Open [http://localhost:8501](http://localhost:8501) in your browser.

---

## Using the App

### Q&A Page (main page)

1. **Choose a model** — OpenAI GPT-5 or DeepSeek-V3-0324.
2. **Enter your GitHub Personal Access Token** (see above).
3. **Enter the PostgreSQL connection string** (pre-filled from `.env`).
4. Click **Connect**.
5. Type questions in the chat input and receive answers grounded in your documents.

### Upload Documents Page

1. Navigate to **Upload Documents** in the left sidebar.
2. Drag and drop or browse for PDF, TXT, or DOCX files.
3. Click **Process & Store**.  
   Documents are split into 500-character chunks, embedded with `text-embedding-3-small`, and stored in PostgreSQL.

---

## Architecture

```
User Question
      │
      ▼
 Streamlit UI  ──►  rag_backend.rag_response()
                          │
            ┌─────────────┴──────────────┐
            │                            │
    pgvector retriever           LLM (GitHub Models)
    (top-5 similar chunks)       GPT-5  OR  DeepSeek
            │                            │
            └─────────────┬──────────────┘
                          │
                   LangChain LCEL chain
                   (RunnableParallel + RAG_PROMPT)
                          │
                     Final Answer
```

**Embeddings:** `text-embedding-3-small` (OpenAI, via GitHub Models endpoint)  
**Vector store:** PostgreSQL with the `langchain_pg_embedding` table managed by `langchain-postgres`  
**Chunk strategy:** `RecursiveCharacterTextSplitter` — 500 chars, 50-char overlap

---

## Environment Variables

| Variable | Default (Docker) | Description |
|---|---|---|
| `PGVECTOR_CONNECTION_STRING` | `postgresql+psycopg://postgres:postgres@localhost:54322/ragdb` | psycopg3 connection string to PostgreSQL |

The GitHub token and model selection are entered at runtime in the Streamlit UI and are never written to disk.

---

## Docker Reference

| Command | Effect |
|---|---|
| `docker compose up -d` | Start container in the background |
| `docker compose ps` | Check container health |
| `docker compose logs postgres` | View PostgreSQL logs |
| `docker compose down` | Stop container (data preserved) |
| `docker compose down -v` | Stop and delete all data |

**Container details**

| Setting | Value |
|---|---|
| Image | `postgres:17-alpine` + pgvector (built via `Dockerfile`) |
| Host port | `54322` |
| Database | `ragdb` |
| Username | `postgres` |
| Password | `postgres` |

> For a non-Docker PostgreSQL install, run `setup.sql` manually and update `PGVECTOR_CONNECTION_STRING` in `.env` to point to your instance.

---

## Rate Limits (GitHub Models free tier)

| Model | Requests/day | Requests/min |
|---|---|---|
| GPT-5 | 8 (Copilot Pro) | 1 |
| DeepSeek-V3-0324 | 50 | 10 |

For higher limits, [opt in to paid usage](https://docs.github.com/en/billing/managing-billing-for-your-products/about-billing-for-github-models) or bring your own API keys.
