# TRACEFORGE — Devpost & Hackathon Submission Assets

## 1. Concise Devpost Project Description

### Tagline
Turn any GitHub repository into a persistent **Relate by Neo4j** knowledge graph for dependency exploration, multi-hop change impact analysis, and graph-grounded AI investigation.

### Inspiration & Problem Statement
Before refactoring a shared helper or core class in an unfamiliar codebase, engineers typically fall back on plain text search (`grep`). Text search cannot distinguish callers from string matches, misses multi-hop cascading dependencies, and offers no visibility into which downstream callers lack test coverage.

### What It Does
**TRACEFORGE** safely shallow-clones public GitHub repositories (`shell=False`, symlink traversal disabled, no code execution), parses Python (`ast`) and JavaScript/TypeScript/JSX/TSX (`tree-sitter`) statically, and persists files, modules, classes, functions, imports, dependencies, and tests inside **Relate by Neo4j (`relate-db`)**. Developers can:
1. Explore an auto-fitted interactive dependency graph (`CONTAINS`, `IMPORTS`, `CALLS`, `INSTANTIATES`, `DEPENDS_ON`, `TESTS`) with incoming/outgoing inspection and bounded source excerpts.
2. Run multi-hop reverse Cypher traversal (`1..5` hops) to separate **Direct Affected**, **Indirect Affected**, **Existing Connected Tests**, and **Uncovered Components**—distinct from heuristic blast-radius scoring and optional Gemini-synthesized failure scenarios.
3. Ask natural-language questions grounded strictly in retrieved Relate graph paths and line-numbered snippets, with automatic deterministic fallback when no API key is configured or upstream quotas (`429`/`503`) occur.

### Architecture Overview
- **Frontend:** React 19, TypeScript, Tailwind CSS v4, `@xyflow/react` + `@dagrejs/dagre`, served cleanly via Vite locally or multi-stage Nginx (`dist/`) in production.
- **Backend:** FastAPI + Pydantic v2 running as a single Uvicorn worker (`--workers 1`), protected by optional `X-Demo-Token` auth and per-IP sliding-window rate limits on mutating/AI routes.
- **Primary Graph Engine:** Embedded **Relate by Neo4j (`relate-db==1.5.0`)** persisted to disk (`traceforge.rl`), queried via real parameterized Cypher.
- **AI Layer:** Google Gemini Interactions API (`gemini-3.8-flash` with `503` model fallback, `429` quota cooldown, and LRU caching) + OpenAI-compatible support + zero-key deterministic Relate retrieval.

---

## 2. 2–3 Minute Demo Script & Narration

1. **0:00 – 0:25 | Dashboard & Persistence (`pallets/itsdangerous` + `AXIORA`)**
   * *Action:* Show Dashboard on `http://localhost:5173`. Highlight `Relate by Neo4j · Connected · v1.5.0 · Persistent` in the sidebar and real counts (`15` files, `135` symbols, `209` dependencies, `49` tests, `1017` edges). Switch briefly to `Swastik-Pradhan/AXIORA` (`47` JS files, `0` tests clearly labeled `"Analyzed · 0 matching test files found"`), then back to `itsdangerous`.
   * *Narration:* *"TRACEFORGE ingests public Python and JS/TS repositories safely without executing target code and stores the entire symbol and call graph inside embedded Relate by Neo4j on disk—surviving server restarts with zero external database setup."*
2. **0:25 – 1:05 | Dependency Graph Explorer**
   * *Action:* Open **Dependency Graph** (showing top-to-bottom auto-fitted layout, color legend, and `Fit View`). Filter `want_bytes` and click `want_bytes` (`src/itsdangerous/encoding.py:11`) to open Node Inspector (`22` incoming relationships + source excerpt).
   * *Narration:* *"Instead of raw grep hits, we see exact structural relationships—CONTAINS, IMPORTS, CALLS, INSTANTIATES, and TESTS—alongside line-accurate code excerpts."*
3. **1:05 – 1:55 | Multi-Hop Change Impact Analysis**
   * *Action:* Click **Analyze Impact** from Node Inspector and run a `4`-hop impact analysis on `want_bytes`. Point out the **DETERMINISTIC GRAPH & HEURISTIC** summary (`22` direct, `10` indirect, `48` connected tests, `1` coverage gap in `src/itsdangerous/__init__.py`) versus the separate **AI-Assisted Change Assessment** panel.
   * *Narration:* *"TRACEFORGE keeps confirmed Cypher graph facts cleanly separated from heuristic blast-radius risk and Gemini-generated failure scenarios, showing both potential breakages and where test coverage is missing."*
4. **1:55 – 2:35 | Graph-Grounded AI Investigation & Fallback**
   * *Action:* Open **AI Investigation** (`Configured: gemini · gemini-3.8-flash`), ask *"What happens if want_bytes is modified?"*, expand **Retrieved Dependency Paths** and **Graph Evidence & Source References**, and re-ask to demonstrate `CACHED RESPONSE` (or deterministic `RELATE GRAPH FALLBACK` under quota/key absence).
   * *Narration:* *"Every AI answer cites retrieved Relate paths and snippets—and if Gemini is unavailable or rate-limited, TRACEFORGE automatically falls back to deterministic Relate retrieval without breaking."*
5. **2:35 – 2:55 | Settings, Security & Production Readiness**
   * *Action:* Show **Settings & System Diagnostics** (Relate storage status, AST/Tree-sitter parsers, ingestion guardrails, demo token protection, and per-IP rate limits).

---

## 3. Screenshot Checklist

- [x] **Dependency Graph Explorer (`pallets/itsdangerous`)** — captured at [docs/screenshots/dependency-graph.png](screenshots/dependency-graph.png)
- [ ] **Dashboard Overview (`pallets/itsdangerous` & `AXIORA`)** — capture real metric cards and zero-test indicator
- [ ] **Node Inspector (`want_bytes`)** — capture incoming `22` relationships + Source Excerpt
- [ ] **Change Impact Analysis (`want_bytes`)** — capture `DETERMINISTIC GRAPH & HEURISTIC` summary + `AI-Assisted Change Assessment`
- [ ] **AI Investigation** — capture `Configured` vs executed model badge, `CACHED RESPONSE` / fallback banner, and expanded Graph Evidence
- [ ] **Settings & Diagnostics** — capture `Relate by Neo4j` primary status, ingestion guardrails, and Demo Access & Rate Limiting panel

---

## 4. Truthful Limitations

- **Static Extraction Only:** Analysis relies on Python `ast` and JS/TS `tree-sitter`; dynamic runtime dispatch, reflection, metaprogramming, runtime DI, and network/RPC calls cannot be guaranteed to resolve statically.
- **Conservative Method Resolution:** Ambiguous calls where multiple unrelated classes define the same method name are skipped rather than creating false `CALLS` edges.
- **Estimates vs. Runtime Guarantees:** Heuristic risk levels and AI change assessments measure static blast-radius exposure and analytical risk—they do not guarantee detection of all runtime breaking changes.
- **Repository Guardrails & Language Scope:** Analyzes `.py`, `.js`, `.jsx`, `.mjs`, `.ts`, and `.tsx` within configured bounds (`150 MB`, `1500` files); other languages are counted as skipped.
- **Single-Instance Concurrency & Quotas:** Relate's embedded file lock and in-memory job/cache/rate-limit stores require a single backend worker (`--workers 1`). Live AI synthesis depends on external provider uptime and rate limits (`HTTP 429`/`503` fall back safely to Relate deterministic retrieval).
