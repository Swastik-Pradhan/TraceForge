# TRACEFORGE — AI-Powered Codebase Intelligence

**TRACEFORGE** transforms public GitHub repositories into a persistent **Relate by Neo4j** knowledge graph so developers can explore cross-file architecture, trace direct and indirect change blast radius before modifying code, identify test coverage gaps, and investigate dependencies through graph-grounded AI queries.

---

## Access Key to unlock Gemini 3.5 flash in the app

Access Key: 38f873261ef38c0ee05fa43517ff9637

---

## Problem Statement

Understanding how a change cascades across an unfamiliar codebase is error-prone with plain text search alone. `grep` matches identifiers by name without distinguishing callers, class instantiations, imports, or test links—and provides no multi-hop dependency path or coverage-gap visibility before refactoring a shared module.

---

## Key Features

- **Safe Public GitHub Ingestion:** Validates public `https://github.com/<owner>/<repo>` URLs and optional branch names against strict allowlists, shallow-clones with `shell=False` and symlink traversal disabled, enforces repository size/file bounds, and never executes target repository code.
- **Static Multi-Language AST & Tree-sitter Parsing:** Extracts files, modules, classes, functions, imports, external package dependencies, constructor/instance method calls, and test suites across Python (`ast`) and JavaScript/TypeScript/JSX/TSX (`tree-sitter`), while skipping unsupported files gracefully.
- **Persistent Relate by Neo4j Knowledge Graph:** Stores repository entities and `CONTAINS`, `IMPORTS`, `CALLS`, `INSTANTIATES`, `DEPENDS_ON`, and `TESTS` edges in an embedded on-disk `.rl` graph database (`relate-db==1.5.0`) queried via Cypher.
- **Interactive Dependency Graph Explorer:** Visualizes filtered subgraphs via React Flow + Dagre auto-layout with node/edge filtering, neighborhood focus (`1–3` hops), edge legend, fit-to-view controls, incoming/outgoing relationship inspection, and bounded source code excerpts.
- **Multi-Hop Change Impact Analysis:** Traverses reverse dependency paths (`1..depth` hops) from any selected file, class, or function to separate **Direct Affected**, **Indirect Affected**, **Existing Connected Tests**, and **Uncovered Components**, alongside a clearly separated heuristic risk score and optional AI-assisted change assessment.
- **Graph-Grounded AI Investigation:** Supports Google Gemini (Interactions API), OpenAI-compatible endpoints, and a built-in zero-API-key deterministic Relate retrieval mode. Prompts are grounded strictly in retrieved Relate graph paths and bounded source excerpts, with cached-response badges and automatic fallback on provider errors or rate limits.

---

## Architecture Overview

```text
React 19 + Vite + React Flow (Frontend)
        │  HTTP JSON (VITE_API_BASE_URL)
        ▼
FastAPI + Pydantic v2 (Backend API, single worker)
  ├── Git Ingestion (shallow clone, safety guardrails, sample loader)
  ├── Static Analyzers (Python ast + JS/TS tree-sitter)
  ├── Graph Store Abstraction
  │     ├── Primary: Relate by Neo4j (relate-db, embedded persistent .rl file)
  │     └── Optional Secondary: Neo4j Server (Bolt driver when explicitly enabled)
  ├── Impact Analyzer (multi-hop reverse Cypher traversal + deterministic heuristic)
  └── AI Investigator (Gemini / OpenAI-compatible + deterministic Relate fallback)
```

### How Relate by Neo4j Is Used

TRACEFORGE embeds **Relate by Neo4j (`relate-db==1.5.0`)** directly inside the FastAPI backend—no external Neo4j server container is required:

1. **Schema Initialization:** On startup, `RelateGraphClient` verifies connectivity and creates uniqueness constraints and indexes across `Repository`, `File`, `Module`, `Class`, `Function`, `Import`, `Dependency`, and `Test` nodes.
2. **Idempotent Graph Persistence:** Parsed entities and relationships are persisted via batched parameterized Cypher `MERGE` queries (`CONTAINS`, `IMPORTS`, `CALLS`, `INSTANTIATES`, `DEPENDS_ON`, `TESTS`), scoped by `repo_id`.
3. **Cypher Queries & Multi-Hop Traversal:** Graph Explorer queries, Impact Analysis (`MATCH path = (affected)-[rels:IMPORTS|CALLS|INSTANTIATES|DEPENDS_ON*1..4]->(target)`), test-coverage gap checks, and AI Investigation context retrieval all query the persisted `.rl` store directly.
4. **Thread-Safe Access:** Per-store reentrant locks coordinate multi-threaded FastAPI reads and background ingestion writes while honoring Relate's single-writer file rules.

---

## Technology Stack

- **Graph Engine:** Relate by Neo4j (`relate-db==1.5.0`), optional Neo4j Bolt compatibility (`neo4j==5.27.0`)
- **Backend:** Python 3.13, FastAPI (`0.115.6`), Uvicorn, Pydantic v2, `httpx`, `tree-sitter` (`0.23.2`), `tree-sitter-javascript`, `tree-sitter-typescript`
- **Frontend:** React 19, TypeScript, Vite 6, Tailwind CSS v4, `@xyflow/react`, `@dagrejs/dagre`, `lucide-react`
- **Testing:** `pytest`, `pytest-asyncio`, `tsc -b && vite build`

---

## Screenshots

### Dependency Graph Explorer (`pallets/itsdangerous`)
![TRACEFORGE Dependency Graph Explorer](docs/screenshots/dependency-graph.png)

> See [docs/HACKATHON_PITCH.md](docs/HACKATHON_PITCH.md) for the full 2–3 minute demo sequence, narration script, and recommended presentation captures.

---

## Local Installation & Startup

### Prerequisites

- Python `3.11+` (tested with `Python 3.13`)
- Node.js `20+` and `npm`
- `git` CLI available on `PATH` (for cloning public GitHub repositories)

### 1. Configure Environment Variables

Copy `.env.example` to `.env` at the repository root and customize as needed:

```bash
cp .env.example .env
```

Key environment variables (never commit `.env` or expose `LLM_API_KEY`):

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `GRAPH_BACKEND` | `relate` | Primary graph backend (`relate` recommended, or `neo4j`). |
| `RELATE_DB_PATH` | `./data/graphs/traceforge.rl` | On-disk path for persistent Relate by Neo4j storage (resolved relative to `backend/`). |
| `NEO4J_SECONDARY_ENABLED` | `false` | Optional secondary Bolt server diagnostics/compatibility toggle. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000` | Comma-separated allowed browser origins. |
| `CORS_ORIGIN_REGEX` | *(empty)* | Optional regex for preview deployments (e.g., `https://trace-forge.*\.vercel\.app`). |
| `DEMO_ACCESS_TOKEN` | *(empty)* | Optional shared passcode protecting ingest, delete, impact, and AI routes (`X-Demo-Token` or Bearer). Leave empty locally. |
| `DEMO_AUTH_REQUIRED` | `false` | Fail-closed flag; when `true`, protected routes require `DEMO_ACCESS_TOKEN` to be set. |
| `RATE_LIMIT_ENABLED` | `true` | Enables thread-safe per-IP sliding-window rate limiting on ingest, delete, and AI routes. |
| `RATE_LIMIT_INGEST_PER_MIN` | `6` | Max repository ingest requests per IP per 60s window. |
| `RATE_LIMIT_MUTATE_PER_MIN` | `20` | Max repository delete requests per IP per 60s window. |
| `RATE_LIMIT_AI_PER_MIN` | `20` | Max AI investigation & impact requests per IP per 60s window. |
| `TRUST_PROXY_HEADERS` | `false` | Trust `X-Forwarded-For` leftmost client IP when running behind a trusted reverse proxy. |
| `REPOS_STORAGE_DIR` | `./data/repos` | Local workspace cache for cloned source files (used for code excerpts). |
| `MAX_REPO_SIZE_MB` | `150` | Maximum permitted cloned repository size. |
| `MAX_FILES_PER_REPO` | `1500` | Maximum parsed files per repository. |
| `GIT_CLONE_TIMEOUT_SECONDS` | `120` | Subprocess timeout for `git clone`. |
| `LLM_PROVIDER` | `none` | `none` (deterministic Relate retrieval), `gemini`, or `openai_compatible`. |
| `LLM_API_KEY` | *(empty)* | Server-side provider API key (never sent to frontend). |
| `LLM_MODEL` | *(provider default)* | Model identifier (e.g., `gemini-3.8-flash` or `gpt-4o-mini`). |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Custom base URL for OpenAI-compatible providers. |
| `LLM_TIMEOUT_SECONDS` | `30` | HTTP request timeout for LLM calls. |
| `LLM_MAX_CONTEXT_CHARS` | `16000` | Character budget for serialized Relate evidence sent to the LLM. |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Frontend API base URL (baked into Vite bundle at build time). |

### 2. Backend Setup & Startup

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> **Important:** Run Uvicorn as a **single worker process** (`--workers 1`, the default) so Relate by Neo4j holds an uncontested write lock on `traceforge.rl` and in-memory job tracking remains consistent.

### 3. Frontend Setup & Startup

```bash
cd frontend
npm install
npm run dev
```

Open **TRACEFORGE** at `http://localhost:5173` and FastAPI interactive docs at `http://127.0.0.1:8000/docs`.

---

## Gemini Configuration

TRACEFORGE integrates with the Google Gemini Interactions API server-side (`https://generativelanguage.googleapis.com/v1beta/interactions`):

```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.8-flash
LLM_API_KEY=your_gemini_api_key_here
```

- **Resilience & Transparency:** If the configured model returns HTTP `503` (transient high demand) or times out, `GeminiProvider` retries fallback Gemini Flash models (`gemini-3.5-flash-lite`, `gemini-3-flash-preview`, `gemini-3.1-flash-lite`) and displays both the configured model and the actual executed model in the UI.
- **Deterministic Fallback & Quota Cooldown:** On missing keys or `400`/`401`/`403`/`429` errors, TRACEFORGE falls back cleanly to Relate by Neo4j deterministic graph retrieval without exposing API keys. After an upstream `HTTP 429` quota error, a short per-key cooldown (`45s`) avoids repeatedly hammering the Gemini API.

---

## Testing & Verification

Run the backend test suite:

```bash
cd backend
pytest -v
```

To also execute the optional live external LLM integration test (`test_live_llm_provider_integration`), export `TRACEFORGE_LIVE_LLM_TEST=1` and `LLM_API_KEY` in your shell before running `pytest -v`.

Verify the frontend TypeScript check and production bundle:

```bash
cd frontend
npm run build
```

---

## Deployment, Security & Persistence Notes

- **Public Demo Authentication & Rate Limiting:** Leave `DEMO_ACCESS_TOKEN` empty for local development. Before exposing TRACEFORGE publicly, set a strong `DEMO_ACCESS_TOKEN` (and/or `DEMO_AUTH_REQUIRED=true`); all repository ingest, delete, impact-analysis, and AI investigation routes then require `X-Demo-Token` (or `Authorization: Bearer <token>`), enterable once in the browser UI (`sessionStorage`, never baked into JS bundles). Per-IP sliding-window rate limits (`RATE_LIMIT_*_PER_MIN`) protect expensive routes by default while `GET /api/health` remains open without exposing secrets or host filesystem paths.
- **Persistent Storage Requirement:** Relate by Neo4j stores its database in `RELATE_DB_PATH` (`/app/data/graphs/traceforge.rl`). Do **not** deploy the backend to an ephemeral filesystem without a mounted persistent volume—otherwise restarts/redeploys will erase analyzed graphs. Also mount `/app/data/repos` (`REPOS_STORAGE_DIR`) so source code excerpts persist across restarts.
- **Production Frontend & API URL:** [frontend/Dockerfile](frontend/Dockerfile) uses a multi-stage build (`node:22-alpine` → `nginx:1.27-alpine` on port `5173`) serving prebuilt static assets with SPA fallback and optional runtime `VITE_API_BASE_URL` injection via `/env-config.js`. Set backend `CORS_ORIGINS` to your production frontend origin(s).
- **Single-Worker Startup, `PORT` Binding & Health Check:** [backend/Dockerfile](backend/Dockerfile) runs `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1` and configures a container `HEALTHCHECK` against `GET /api/health` on the active port. Preserving `--workers 1` keeps Relate's write lock and in-memory job tracking consistent.
- **Render Docker Backend Settings:** When deploying the backend Web Service on Render using Docker, set **Root Directory** to blank, **Dockerfile Path** to `backend/Dockerfile`, and **Docker Build Context Directory** to `backend` (paired with `backend/.dockerignore`), and set `TRUST_PROXY_HEADERS=true` and `CORS_ORIGINS` to your deployed frontend origin. Note that Render free instances use an ephemeral filesystem (analyzed graphs reset on redeploy/spin-down unless a persistent disk is attached).
- **Recommended Hosting:** Deploy as a single container/VM (`1–2 GB RAM`, `1 vCPU`) with an attached persistent disk (e.g., Railway Volume, Fly.io Volume, Render Persistent Disk, or a small VPS with Docker Compose + Caddy/Nginx TLS).

---

## Known Limitations

- **Static Analysis Scope:** Dependency extraction relies on Python `ast` and JS/TS `tree-sitter`. Dynamic dispatch, runtime dependency injection, monkey-patching, metaprogramming, and cross-service HTTP/RPC calls cannot be guaranteed to resolve statically.
- **Conservative Method Resolution:** Ambiguous method names across multiple classes are intentionally skipped rather than creating false `CALLS` edges.
- **Heuristic & AI Boundaries:** Heuristic blast-radius risk levels and AI failure scenarios are analytical estimates derived from statically extracted graph paths—they indicate exposure, not guaranteed runtime failures.
- **Upstream LLM Quotas & Availability:** Live Gemini synthesis depends on upstream API availability and rate-limit quotas (for example, transient `503` triggers automatic model fallback and `429` activates deterministic Relate cooldown fallback).
- **Scale Limits & File Exclusions:** Default ingestion guardrails cap repositories at `150 MB` and `1500` files and skip files in unsupported languages.
- **Single-Node Concurrency:** Embedded Relate locking and in-memory job/cache/rate-limit stores target single-instance backend deployment (`--workers 1`).
