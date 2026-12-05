"""JSON report — turn a RunResult into a structured, machine-readable file."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from ..models import RunResult
from ..severity import health_score, verdict
from ..inspector import safe_filename


def run_to_dict(run: RunResult) -> dict:
    return {
        "start_url": run.start_url,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "ai_provider": run.ai_provider,
        "summary": {
            "pages": len(run.pages),
            "total_checks": run.total_checks,
            "passed": run.passed_checks,
            "failed": run.failed_checks,
            "warnings": run.warned_checks,
            "issues_by_severity": run.issues_by_severity,
            "health_score": health_score(run),
            "verdict": verdict(run),
        },
        "pages": [asdict(page) for page in run.pages],
    }


def write_json(run: RunResult, cfg) -> str:
    data = run_to_dict(run)
    name = f"qa_report_{safe_filename(run.start_url)}.json"
    path = str(Path(cfg.output_dir) / name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    return path