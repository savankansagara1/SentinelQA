# SentinelQA — Pure AI Visual Website QA Agent

An agentic Website QA platform powered by **Playwright**, **Gemini function-calling**, and **Gemini Vision** — organized cleanly into `backend/` and `frontend/`.

- **100% AI-driven**: No hardcoded issue verdicts or rule-based fallbacks. Gemini decides which tools to call, inspects screenshots visually, and synthesizes deduplicated, prioritized issues with explanations and fixes.
- **Multi-key rotation**: Configure 2–3+ Gemini API keys (`GEMINI_API_KEYS`); if one key hits quota or fails, the agent automatically rotates to the next key.
- **Graceful service-down handling**: If all keys fail or none are configured, the UI and CLI display a clear *"AI Service Unavailable — please check again later"* message.

---

## Project Structure

```
ai-qa-agent/
├── backend/
│   ├── qa_agent/          # Core agent, tools, Gemini Vision, key pool, reports
│   │   ├── ai/            # key_pool.py (multi-key rotation), vision.py
│   │   ├── tools/         # Deterministic browser fact-gathering tools
│   │   └── report/        # Self-contained HTML & JSON report generators
│   └── server/            # FastAPI REST + SSE streaming API
├── frontend/              # Professional SPA web dashboard (HTML/CSS/JS)
├── demo/buggy-site/       # Bundled multi-page buggy site for testing
├── run_demo.py            # Demo runner
├── .env.example
└── requirements.txt
```

---

## Quick Start

### 1. Install dependencies
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure Gemini API keys
```bash
copy .env.example .env
# Add 1 or more keys in .env:
# GEMINI_API_KEYS=your_key_1,your_key_2,your_key_3
```

### 3. Launch the Web App
```bash
python -m backend.server
```
Open **http://127.0.0.1:8000** in your browser.

### 4. Run Demo or CLI
```bash
python run_demo.py
python -m backend.qa_agent https://example.com --max-pages 5 --open
```
