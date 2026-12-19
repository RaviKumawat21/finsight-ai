# FinSight AI — Investor Intelligence Platform

Upload a company's annual report (PDF) and FinSight turns it into a dashboard of key
financial metrics and insights, plus a chat assistant that answers questions about the
report with page citations.

## What it does

- **Upload** an annual report or 10-K (PDF).
- **KPIs extracted once** per report and stored in the database: revenue, net income,
  operating income, operating cash flow, total assets, total liabilities (with prior-year
  values), plus an executive summary, key insights, top risk factors and growth drivers.
- **Dashboard** reads KPIs straight from the database: no vector search or LLM call when
  you open it.
- **Ask** questions in plain language ("Why did revenue increase in 2024?"). Answers are
  grounded in retrieved report text and cite their sources.

## Architecture

```
PDF ─► Markdown (pymupdf4llm, per page)
    ─► semantic chunking (paragraph embeddings, split where similarity drops)
    ─► Azure AI Search (chunk text + vectors + company/year/page metadata)
    ─► KPI extraction: one keyword search per KPI ─► GPT (structured JSON) ─► SQLite
                                                                               │
React dashboard ◄── FastAPI ◄──────────────────────────────────────────────────┘
React chat ─► FastAPI ─► hybrid search (BM25 + vector) ─► GPT (streamed answer + citations)
```

| Layer | Technology |
| --- | --- |
| UI | React 19 + Vite (served by FastAPI in production) |
| API | FastAPI |
| Vector store | Azure AI Search (hybrid keyword + vector) |
| LLM and embeddings | Azure OpenAI (GPT-5, text-embedding-3-small) |
| Database | SQLite via SQLAlchemy (no managed database needed) |
| Deployment | Docker image (ACR) on AKS, see `deploy/k8s/` |

Azure Database for PostgreSQL from the original design is replaced with a local SQLite
file to avoid its cost. Set `DATABASE_URL` to switch to any SQLAlchemy database (for
example a self-hosted Postgres) without code changes.

### Project layout

```
app/          FastAPI app and routes (/api/reports, /api/chat)
core/         settings from .env
database/     SQLAlchemy models and repository
ingestion/    PDF → Markdown, semantic chunking, ingestion pipeline and CLI
llm/          Azure OpenAI clients (structured output, streaming, embeddings)
rag/          KPI extraction and chat RAG
vectorstore/  Azure AI Search index schema and client
frontend/     React app
deploy/k8s/   AKS manifests
tests/        pytest suite (Azure calls are mocked)
```

## Running locally

Requirements: Python 3.10+, Node 20+, an Azure OpenAI resource (chat + embedding
deployments) and an Azure AI Search service.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in your Azure keys
```

Build the web app and start the server:

```bash
cd frontend && npm install && npm run build && cd ..
uvicorn app.main:app --reload
```

Open http://localhost:8000. The search index is created (or missing fields are added) on startup.

For frontend development with hot reload, run the API as above and in another terminal:

```bash
cd frontend && npm run dev   # http://localhost:5173, proxies /api to :8000
```

### Ingesting from the command line

```bash
python -m ingestion.ingest_document "data/raw pdfs/2024_Apple.pdf"
python -m ingestion.ingest_document "data/raw pdfs"          # a whole folder
```

Company and year come from names like `2024_Apple.pdf`, or pass `--company` and `--year`.

## Keeping Azure costs down

- KPIs are extracted **once per report** (a single GPT call) and stored; the dashboard never re-runs it.
- KPI retrieval uses keyword search only, so it needs no embedding calls.
- Semantic chunking embeds each paragraph once (not every sentence).
- Re-uploading or retrying a report **reuses chunks already in the index** instead of embedding again.
  Chunks indexed before reports were tracked (same company, year and file name) are adopted as they are.
- Each chat question costs one small query embedding and one GPT call.
- `EXTRACTION_REASONING_EFFORT` / `CHAT_REASONING_EFFORT` (default `low`) control GPT-5 reasoning cost.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a temporary SQLite database and fake the vector store and LLM, so they make no Azure calls.

## Deploying to AKS

```bash
docker build -t <registry>.azurecr.io/finsight:latest .
docker push <registry>.azurecr.io/finsight:latest
kubectl create secret generic finsight-secrets --from-env-file=.env
kubectl apply -f deploy/k8s/finsight.yaml
```

SQLite and uploaded PDFs live on a persistent volume, so the deployment runs one replica.
To scale out, point `DATABASE_URL` at a server database.

## Known gaps

From the design notes: authentication/SSO, a cache layer, centralized monitoring and
fine-grained IAM are not included yet.
