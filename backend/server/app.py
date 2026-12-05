"""FastAPI backend — REST API + Server-Sent Events (SSE) + static frontend."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from qa_agent.agent import run_qa
from qa_agent.ai.key_pool import AIServiceUnavailableError
from qa_agent.config import Config, DEFAULT_VIEWPORTS
from qa_agent.report.html_report import write_html
from qa_agent.report.json_report import run_to_dict, write_json
from qa_agent.report.pdf_report import write_pdf
from qa_agent.severity import health_score, verdict

FRONTEND_DIR = ROOT_DIR / "frontend" / "dist"
if not FRONTEND_DIR.exists():
    FRONTEND_DIR = ROOT_DIR / "frontend"
DEMO_DIR = ROOT_DIR / "demo" / "buggy-site"
RUNS_DIR = ROOT_DIR / "reports" / "web_runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


class ScanRequest(BaseModel):
    url: str
    max_pages: int = Field(default=3, ge=1, le=15)
    viewports: list[str] = Field(default_factory=lambda: ["desktop", "tablet", "mobile"])


@dataclass
class ScanJob:
    scan_id: str
    url: str
    started_at: str
    status: str = "running"
    ai_provider: str = "gemini"
    score: int | None = None
    verdict: str = "Running..."
    issues_count: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    subscribers: list[asyncio.Queue] = field(default_factory=list)
    result_data: dict[str, Any] | None = None
    html_path: str | None = None
    json_path: str | None = None
    pdf_path: str | None = None
    screenshot_dir: Path = field(default_factory=lambda: RUNS_DIR)
    error: str | None = None


_SCANS: dict[str, ScanJob] = {}
_LOCK = threading.Lock()
_LOOP: asyncio.AbstractEventLoop | None = None


def _viewport_tuples(names: list[str]) -> list[tuple[str, int, int]]:
    by_name = {v[0]: v for v in DEFAULT_VIEWPORTS}
    selected = [by_name[n.lower()] for n in names if n.lower() in by_name]
    return selected or list(DEFAULT_VIEWPORTS)


def _rewrite_screenshots(scan_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """Attach web-accessible screenshot_url fields to pages and issues."""
    flat_issues: list[dict[str, Any]] = []
    for page in data.get("pages", []):
        shots_urls: dict[str, str] = {}
        for vp, path_str in (page.get("screenshots") or {}).items():
            if path_str:
                fname = Path(path_str).name
                shots_urls[vp] = f"/api/scans/{scan_id}/screenshots/{fname}"
        page["screenshot_urls"] = shots_urls
        for issue in page.get("issues", []):
            ev = issue.get("evidence") or {}
            if ev.get("screenshot"):
                ev["screenshot_url"] = f"/api/scans/{scan_id}/screenshots/{Path(ev['screenshot']).name}"
            flat_issues.append(issue)

    sev_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
    flat_issues.sort(key=lambda i: sev_rank.get(i.get("severity", "Medium"), 5))
    data["issues"] = flat_issues
    data["trace"] = [t for p in data.get("pages", []) for t in p.get("trace", [])]
    return data


def _push_event(job: ScanJob, kind: str, message: str, data: dict[str, Any] | None = None) -> None:
    payload_data = dict(data or {})
    if kind == "screenshot" and payload_data.get("path"):
        fname = Path(payload_data["path"]).name
        payload_data["url_path"] = f"/api/scans/{job.scan_id}/screenshots/{fname}"

    evt = {
        "type": kind,
        "message": message,
        "data": payload_data,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    with _LOCK:
        job.events.append(evt)
        subs = list(job.subscribers)

    if _LOOP is not None:
        for q in subs:
            _LOOP.call_soon_threadsafe(q.put_nowait, evt)


def _run_scan_worker(job: ScanJob, req: ScanRequest) -> None:
    try:
        out_dir = RUNS_DIR / job.scan_id
        shot_dir = out_dir / "screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        shot_dir.mkdir(parents=True, exist_ok=True)
        job.screenshot_dir = shot_dir

        cfg = Config.load(
            start_url=job.url,
            max_pages=req.max_pages,
            max_depth=1,
            viewports=_viewport_tuples(req.viewports),
            output_dir=str(out_dir),
            screenshot_dir=str(shot_dir),
        )

        run = run_qa(cfg, on_event=lambda k, m, d: _push_event(job, k, m, d))
        json_path = write_json(run, cfg)
        html_path = write_html(run, cfg)
        pdf_path = write_pdf(run, cfg)

        data = _rewrite_screenshots(job.scan_id, run_to_dict(run))
        data["scan_id"] = job.scan_id
        data["status"] = "done"

        job.result_data = data
        job.html_path = html_path
        job.json_path = json_path
        job.pdf_path = pdf_path
        job.ai_provider = run.ai_provider
        job.score = health_score(run)
        job.verdict = verdict(run)
        job.issues_count = len(run.all_issues)
        job.status = "done"

        _push_event(job, "done", "QA scan complete", {
            "scan_id": job.scan_id,
            "score": job.score,
            "verdict": job.verdict,
            "ai_provider": job.ai_provider,
            "issues_count": job.issues_count,
        })
    except AIServiceUnavailableError as e:
        job.status = "error"
        job.error = str(e)
        job.verdict = "Service unavailable"
        _push_event(job, "error", "AI service is currently down. Please check again later.", {
            "code": "service_unavailable",
            "detail": str(e),
        })
    except Exception as e:
        job.status = "error"
        job.error = str(e)
        job.verdict = "Scan failed"
        _push_event(job, "error", f"Scan failed: {e}", {"code": "scan_error", "detail": str(e)})


app = FastAPI(title="SentinelQA — AI Visual Website QA Agent", version="2.1.0")


@app.on_event("startup")
async def _capture_loop() -> None:
    global _LOOP
    _LOOP = asyncio.get_running_loop()


@app.get("/api/health")
async def health() -> dict[str, Any]:
    cfg = Config.load()
    keys_count = len(cfg.gemini_api_keys)
    return {
        "status": "online" if keys_count > 0 else "unavailable",
        "keys_configured": keys_count,
        "model": cfg.gemini_model,
    }


@app.post("/api/scans")
async def create_scan(req: ScanRequest, request: Request) -> dict[str, Any]:
    cfg = Config.load()
    if not cfg.gemini_api_keys:
        raise HTTPException(
            status_code=503,
            detail="AI service is currently down or unconfigured. Please check again later.",
        )

    raw_url = req.url.strip()
    if not raw_url:
        raise HTTPException(status_code=400, detail="URL is required.")

    if raw_url.lower() == "demo":
        base = str(request.base_url).rstrip("/")
        target_url = f"{base}/demo-site/index.html"
    else:
        target_url = raw_url if raw_url.startswith(("http://", "https://")) else f"https://{raw_url}"

    scan_id = uuid.uuid4().hex[:10]
    job = ScanJob(
        scan_id=scan_id,
        url=target_url,
        started_at=datetime.now(timezone.utc).isoformat(),
        ai_provider=f"gemini ({cfg.gemini_model})",
    )
    with _LOCK:
        _SCANS[scan_id] = job

    t = threading.Thread(target=_run_scan_worker, args=(job, req), daemon=True)
    t.start()
    return {"scan_id": scan_id, "url": target_url, "status": "running"}


@app.get("/api/scans")
async def list_scans() -> list[dict[str, Any]]:
    with _LOCK:
        jobs = list(_SCANS.values())
    jobs.sort(key=lambda j: j.started_at, reverse=True)
    return [
        {
            "id": j.scan_id,
            "url": j.url,
            "started_at": j.started_at,
            "status": j.status,
            "score": j.score,
            "verdict": j.verdict,
            "ai_provider": j.ai_provider,
            "issues_count": j.issues_count,
        }
        for j in jobs[:25]
    ]


@app.get("/api/scans/{scan_id}")
async def get_scan(scan_id: str) -> dict[str, Any]:
    job = _SCANS.get(scan_id)
    if not job:
        raise HTTPException(status_code=404, detail="Scan not found.")
    if job.result_data is not None:
        return job.result_data
    return {
        "scan_id": job.scan_id,
        "start_url": job.url,
        "started_at": job.started_at,
        "status": job.status,
        "error": job.error,
        "events": job.events,
    }


@app.get("/api/scans/{scan_id}/stream")
async def stream_scan(scan_id: str):
    job = _SCANS.get(scan_id)
    if not job:
        raise HTTPException(status_code=404, detail="Scan not found.")

    q: asyncio.Queue = asyncio.Queue()
    with _LOCK:
        backlog = list(job.events)
        if job.status == "running":
            job.subscribers.append(q)

    async def event_generator():
        try:
            for evt in backlog:
                yield f"data: {json.dumps(evt)}\n\n"
                if evt["type"] in ("done", "error"):
                    return
            while True:
                evt = await q.get()
                yield f"data: {json.dumps(evt)}\n\n"
                if evt["type"] in ("done", "error"):
                    return
        finally:
            with _LOCK:
                if q in job.subscribers:
                    job.subscribers.remove(q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/scans/{scan_id}/report.html")
async def download_html(scan_id: str):
    job = _SCANS.get(scan_id)
    if not job or not job.html_path or not Path(job.html_path).exists():
        raise HTTPException(status_code=404, detail="HTML report not ready.")
    return FileResponse(job.html_path, media_type="text/html", filename=f"qa_report_{scan_id}.html")


@app.get("/api/scans/{scan_id}/report.json")
async def download_json(scan_id: str):
    job = _SCANS.get(scan_id)
    if not job or not job.json_path or not Path(job.json_path).exists():
        raise HTTPException(status_code=404, detail="JSON report not ready.")
    return FileResponse(job.json_path, media_type="application/json", filename=f"qa_report_{scan_id}.json")


@app.get("/api/scans/{scan_id}/report.pdf")
async def download_pdf(scan_id: str):
    job = _SCANS.get(scan_id)
    if not job or not job.pdf_path or not Path(job.pdf_path).exists():
        raise HTTPException(status_code=404, detail="PDF report not ready.")
    return FileResponse(job.pdf_path, media_type="application/pdf", filename=f"SentinelQA_Report_{scan_id}.pdf")


@app.get("/api/scans/{scan_id}/screenshots/{filename}")
async def get_screenshot(scan_id: str, filename: str):
    job = _SCANS.get(scan_id)
    if not job:
        raise HTTPException(status_code=404, detail="Scan not found.")
    safe_name = Path(filename).name
    path = job.screenshot_dir / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Screenshot not found.")
    return FileResponse(str(path), media_type="image/png")


if DEMO_DIR.exists():
    app.mount("/demo-site", StaticFiles(directory=str(DEMO_DIR), html=True), name="demo-site")

if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
