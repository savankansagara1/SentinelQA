# SentinelQA — Autonomous AI Visual & Functional Website QA Agent

<p align="center">
  <strong>An agentic, multimodal Website QA platform powered by Gemini (`gemini-3.5-flash-lite`), Playwright, FastAPI (SSE), and React.</strong>
</p>

SentinelQA replaces brittle, hardcoded QA scripts with an **autonomous AI QA engineer** operating in a bounded **Observe → Think → Act** loop. Given any URL, it crawls same-domain routes, runs deterministic browser inspection tools, captures multi-viewport screenshots, inspects pixels with **Gemini Vision**, and streams its live reasoning trace to a **React + Vite** dashboard before exporting executive **PDF, HTML, and JSON** reports.

---

## Table of Contents
1. [System Architecture](#system-architecture)
2. [Execution Flow (Observe → Think → Act)](#execution-flow-observe--think--act)
3. [Tech Stack & Design Rationale](#tech-stack--design-rationale)
4. [Key Engineering Decisions](#key-engineering-decisions)
5. [Project Structure](#project-structure)
6. [API Reference](#api-reference)
7. [Quick Start](#quick-start)
8. [Known Limitations & Roadmap](#known-limitations--roadmap)

---

## System Architecture

```mermaid
flowchart TD
    User["User / Browser (React 18 + Vite SPA)"] -->|"POST /api/scans"| API["FastAPI Backend (backend/server/app.py)"]
    API -->|"SSE Stream (status, trace, screenshot, issue, done)"| User
    API -->|"Spawns Worker Thread"| Orch["Orchestrator (qa_agent/agent.py)"]

    Orch -->|"Same-domain BFS Crawl"| Crawler["Playwright BrowserSession (crawler.py)"]
    Crawler -->|"Loaded Page"| Core["Agent Core (agent_core.py)"]

    Core <-->|"Function Calling Loop (max 10 steps/page)"| KeyPool["GeminiKeyPool (ai/key_pool.py)"]
    KeyPool <-->|"Key Rotation on 429 / Error"| Gemini["Google Gemini API (gemini-3.5-flash-lite)"]

    Core -->|"9 Deterministic Tools"| Tools["ToolSession (tools/page_tools.py)"]
    Tools -->|"In-Page JS Probes"| DOM["INVENTORY_JS / OVERFLOW_JS / BOXES_JS / CONTRAST_JS"]
    Tools -->|"PNG Screenshots (Desktop / Tablet / Mobile)"| Vision["Gemini Vision (ai/vision.py)"]
    Vision <-->|"Multimodal Image + Telemetry"| KeyPool

    Core -->|"RunResult (Checks, Issues, Trace)"| Reports["Report Generators"]
    Reports --> PDF["A4 Executive PDF (pdf_report.py)"]
    Reports --> HTML["Self-Contained HTML (html_report.py)"]
    Reports --> JSON["Structured JSON (json_report.py)"]
```

---

## Execution Flow (Observe → Think → Act)

```mermaid
sequenceDiagram
    autonumber
    actor U as User (React SPA)
    participant S as FastAPI + SSE
    participant A as Agent Core (Gemini)
    participant P as Playwright Tools
    participant V as Gemini Vision

    U->>S: POST /api/scans {url, max_pages, viewports}
    S-->>U: 200 {scan_id}
    U->>S: GET /api/scans/{id}/stream (EventSource)

    loop Each Crawled Page (up to max_pages)
        S->>P: Launch page & run initial DOM inventory
        A->>P: Observe: get_dom_inventory()
        P-->>A: Title, headings, links, buttons, forms, images counts
        A->>P: Act: check_links() / check_images() / probe_buttons() / fill_forms()
        P-->>A: Objective facts (HTTP codes, naturalWidth=0, JS errors)
        S-->>U: SSE "trace" + "tool" events (live timeline)

        A->>P: Act: set_viewport("mobile") -> screenshot("mobile") -> measure_layout()
        P-->>S: Save PNG & emit SSE "screenshot" thumbnail
        A->>V: analyze_vision("mobile", screenshot_png, layout_facts)
        V-->>A: Visual defects (overlaps, overflow, contrast, clipping)

        Note over A: Synthesize & deduplicate tool facts + vision findings
        S-->>U: SSE "issue" events
    end

    S->>S: Generate PDF, HTML, and JSON reports
    S-->>U: SSE "done" -> Open Results Dashboard
```

---

## Tech Stack & Design Rationale

| Layer | Technology | Why It Was Chosen |
| :--- | :--- | :--- |
| **Agent & Vision** | `google-generativeai` (`gemini-3.5-flash-lite` via `GEMINI_MODEL`) | Native function-calling + multimodal image understanding in one low-latency, free-tier model. |
| **Browser Automation** | `playwright` (`1.49.0`, Headless Chromium) | Direct browser automation (no browser extension or Selenium required). Provides deterministic viewport resizing (`1366×768`, `768×1024`, `375×667`), in-page JS evaluation, console/network event hooks, full-page screenshots, and PDF export. |
| **HTTP Probing** | `httpx` (ThreadPoolExecutor) | Fast concurrent `HEAD`/`GET` link reachability checks without spinning up extra browser tabs. |
| **Backend API** | `FastAPI` + `Uvicorn` + `SSE` | Async HTTP with native `StreamingResponse` for real-time unidirectional agent trace streaming. |
| **Frontend SPA** | `React 18` + `Vite` + `lucide-react` | Componentized UI, real-time `EventSource` state management, SVG health gauge, and instant lightbox previews. |
| **Reporting** | `Jinja2` + Chromium `page.pdf` | Generates self-contained HTML (base64 images), machine-readable JSON, and print-grade A4 PDFs with page numbers. |

---

## Key Engineering Decisions

1. **Deterministic Tools + AI Reasoning (Clean Separation of Concerns)**
   LLMs are poor at counting pixels or checking HTTP status codes, while static rules are poor at judging visual aesthetics or prioritizing impact. Every tool in `backend/qa_agent/tools/page_tools.py` returns **objective facts** (`overflow_px`, `naturalWidth`, `contrast_ratio`, `status_code`), and Gemini handles reasoning, visual perception, severity classification (`Critical` / `High` / `Medium` / `Low`), and fix generation.

2. **Thread-Safe Multi-Key Rotation (`GeminiKeyPool`)**
   Free-tier APIs hit rate limits (`429`) quickly during multi-page crawls. `GeminiKeyPool` (`backend/qa_agent/ai/key_pool.py`) accepts comma-separated or numbered keys (`GEMINI_API_KEYS`, `GEMINI_API_KEY_1..5`) and rotates cleanly across keys on failure. If no keys are configured or all keys fail, it raises `AIServiceUnavailableError` and surfaces a clear `503 Service Unavailable` state in the UI and CLI — **no silent or hardcoded fallbacks**.

3. **Bounded Agent Loop + Completeness Guarantee**
   To prevent runaway tool loops or quota exhaustion, the function-calling loop is capped at `max_agent_steps = 10` per page with `20–25s` request timeouts. After the loop exits, a deterministic completeness guard ensures all configured viewports have screenshots and both `desktop` and `mobile` undergo Gemini Vision inspection.

4. **Safe, Non-Destructive Probing**
   `probe_buttons()` filters out destructive keywords (`buy`, `pay`, `checkout`, `delete`, `remove`, `logout`, `unsubscribe`, `reset`) and `submit` buttons. `fill_forms()` types synthetic values (`test@example.com`, etc.) to verify inputability without submitting data to external backends.

5. **Sync Playwright Offloaded from Async FastAPI**
   Playwright's sync API is executed inside a dedicated background `threading.Thread` per scan, bridging events back to FastAPI's asyncio event loop via `loop.call_soon_threadsafe(...)` into per-subscriber `asyncio.Queue`s.

---

## Project Structure

```text
SentinelQA/
├── backend/
│   ├── qa_agent/
│   │   ├── ai/
│   │   │   ├── key_pool.py        # Thread-safe multi-key Gemini rotation
│   │   │   └── vision.py          # Multimodal screenshot defect analyzer
│   │   ├── tools/
│   │   │   └── page_tools.py      # 9 deterministic browser inspection tools
│   │   ├── report/
│   │   │   ├── html_report.py     # Self-contained HTML report + Agent Trace
│   │   │   ├── json_report.py     # Structured JSON export
│   │   │   └── pdf_report.py      # Executive A4 PDF via headless Chromium
│   │   ├── agent.py               # Top-level crawl + inspection orchestrator
│   │   ├── agent_core.py          # Gemini function-calling loop & issue synthesis
│   │   ├── crawler.py             # Same-domain BFS crawler & BrowserSession
│   │   ├── inspector.py           # DOM inventory & screenshot capture helpers
│   │   ├── js_snippets.py         # In-browser DOM, overflow, box & WCAG contrast probes
│   │   ├── models.py              # Typed dataclasses (Issue, Check, TraceStep, RunResult)
│   │   ├── config.py              # .env loader & multi-key configuration
│   │   ├── severity.py            # Health score (0-100) & verdict calculation
│   │   └── cli.py                 # CLI entry point
│   └── server/
│       ├── app.py                 # FastAPI REST + SSE API & static SPA serving
│       └── __main__.py            # Single-command Uvicorn launcher
├── frontend/
│   ├── src/
│   │   ├── App.jsx                # Root state, SSE EventSource & routing
│   │   ├── styles.css             # Production design system
│   │   └── components/
│   │       ├── Logo.jsx           # Custom SVG optical lens brand mark
│   │       ├── Navbar.jsx         # Glassmorphic topbar + live AI health pill
│   │       ├── StartScreen.jsx    # Command-bar URL input, depth slider & viewport pills
│   │       ├── LiveRunScreen.jsx  # Real-time Agent Trace timeline & screenshot feed
│   │       ├── ResultsDashboard.jsx # SVG HealthGauge, charts, filters & PDF/HTML/JSON
│   │       ├── HistoryView.jsx    # Recent scan history
│   │       └── Lightbox.jsx       # Modal screenshot zoom viewer
│   ├── package.json
│   └── vite.config.js
├── demo/buggy-site/               # Multi-page test target with 10+ intentional defects
├── run_demo.py                    # Standalone demo runner
├── requirements.txt
└── .env.example
```

---

## API Reference

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /api/health` | Returns AI service readiness, active key count, and configured Gemini model. |
| `POST /api/scans` | Starts a background QA scan (`{url, max_pages, viewports}`) and returns `{scan_id}`. Returns `503` if no keys are configured. |
| `GET /api/scans/{id}/stream` | Server-Sent Events stream emitting `status`, `page`, `tool`, `trace`, `screenshot`, `issue`, `done`, and `error`. |
| `GET /api/scans/{id}` | Returns the full structured `RunResult` JSON (summary, pages, issues, traces). |
| `GET /api/scans/{id}/report.pdf` | Downloads the executive A4 PDF QA report. |
| `GET /api/scans/{id}/report.html` | Downloads the self-contained HTML QA report. |
| `GET /api/scans/{id}/report.json` | Downloads the raw JSON QA report. |
| `GET /api/scans` | Lists recent scans for the History view. |

---

## Quick Start

### 1. Backend Setup
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

### 2. Configure Gemini API Keys
```bash
copy .env.example .env
```
Add one or more free-tier keys in `.env`:
```env
GEMINI_API_KEYS=your_key_1,your_key_2
GEMINI_MODEL=gemini-3.5-flash-lite
```

### 3. Build Frontend & Launch Application
```bash
cd frontend
npm install
npm run build
cd ..

python -m backend.server
```
Open **http://127.0.0.1:8000** in your browser and click **Launch Demo** or enter any URL.

> **Frontend Dev Mode**: Run `python -m backend.server` in one terminal and `cd frontend && npm run dev` in another (Vite proxies `/api` and `/demo-site` to `:8000`).

### 4. CLI & Standalone Demo
```bash
# Run bundled multi-page buggy site demo
python run_demo.py

# Run CLI against any site
python -m backend.qa_agent https://example.com --max-pages 5 --open
```

---

## Known Limitations & Roadmap
- **Rate Limits**: Free-tier Gemini keys have per-minute RPM limits; `max_pages` is defaulted to `3` and `max_agent_steps` to `10` to stay within free quotas.
- **Auth & Anti-Bot Walls**: Sites behind login flows or CAPTCHAs are not bypassed.
- **Ephemeral Scan History**: `/api/scans` history is stored in memory per server process (generated HTML/JSON/PDF artifacts are persisted under `reports/web_runs/`).
- **Roadmap**: Persistent SQLite scan history, authenticated session cookie support, and visual diffing across commits.
