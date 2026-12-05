"""The orchestrator — runs the pure AI QA pipeline and returns one RunResult."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from .agent_core import inspect_page
from .ai.key_pool import AIServiceUnavailableError
from .config import Config
from .crawler import crawl_site
from .models import RunResult

EventCallback = Callable[[str, str, dict[str, Any]], None]


def run_qa(cfg: Config, on_event: EventCallback | None = None) -> RunResult:
    if not cfg.gemini_api_keys:
        raise AIServiceUnavailableError(
            "AI service is unavailable: no Gemini API keys configured. "
            "Please add GEMINI_API_KEYS in .env and try again later."
        )

    run = RunResult(start_url=cfg.start_url, ai_provider=f"gemini ({cfg.gemini_model})")
    ai_modes: list[str] = []

    def emit(kind: str, message: str, data: dict | None = None) -> None:
        if on_event:
            try:
                on_event(kind, message, data or {})
            except Exception:
                pass

    print(
        f"[agent] Starting AI QA on {cfg.start_url} "
        f"(up to {cfg.max_pages} pages, {len(cfg.gemini_api_keys)} API key(s))…"
    )
    emit("status", f"Starting AI QA scan of {cfg.start_url}", {
        "url": cfg.start_url,
        "max_pages": cfg.max_pages,
        "keys_available": len(cfg.gemini_api_keys),
    })

    def _analyze(session, page, result, inventory, config):
        emit("page", f"Inspecting {result.url}", {
            "url": result.url,
            "title": result.title,
            "page_index": len(run.pages) + 1,
        })
        if "desktop" in result.screenshots:
            emit("screenshot", "Captured desktop screenshot", {
                "url": result.url,
                "viewport": "desktop",
                "path": result.screenshots["desktop"],
            })
        mode = inspect_page(page, result, inventory, config, on_event=on_event)
        ai_modes.append(mode)

    run.pages = crawl_site(cfg, analyze=_analyze)
    if ai_modes:
        run.ai_provider = ai_modes[0]
    run.finished_at = datetime.now(timezone.utc).isoformat()

    print(
        f"[agent] Done: {len(run.pages)} page(s), "
        f"{run.total_checks} checks, {len(run.all_issues)} issue(s)."
    )
    return run
