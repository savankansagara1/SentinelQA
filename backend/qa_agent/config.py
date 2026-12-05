"""Configuration — every tunable setting in one place."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_VIEWPORTS: list[tuple[str, int, int]] = [
    ("desktop", 1366, 768),
    ("tablet", 768, 1024),
    ("mobile", 375, 667),
]


def _load_dotenv(path: str = ".env") -> None:
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _collect_gemini_keys() -> list[str]:
    """Collect all configured Gemini API keys from env (comma list + numbered vars)."""
    raw_candidates: list[str] = []

    multi = os.environ.get("GEMINI_API_KEYS", "")
    if multi:
        raw_candidates.extend(part.strip() for part in multi.split(","))

    for var in (
        "GEMINI_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
        "GEMINI_API_KEY_5",
    ):
        val = os.environ.get(var, "").strip()
        if val:
            raw_candidates.append(val)

    seen: set[str] = set()
    keys: list[str] = []
    for k in raw_candidates:
        if k and k not in seen:
            seen.add(k)
            keys.append(k)
    return keys


@dataclass
class Config:
    # ---- crawling ----
    start_url: str = ""
    max_pages: int = 5
    max_depth: int = 2
    same_domain_only: bool = True

    # ---- browser ----
    headless: bool = True
    nav_timeout_ms: int = 25000
    viewports: list[tuple[str, int, int]] = field(
        default_factory=lambda: list(DEFAULT_VIEWPORTS)
    )

    # ---- functional testing ----
    link_check_timeout: float = 10.0
    link_check_concurrency: int = 10
    interaction_probe: bool = True
    submit_forms: bool = False

    # ---- visual thresholds ----
    min_tap_target_px: int = 44
    overlap_tolerance_px: int = 2
    check_contrast: bool = True

    # ---- AI (multi-key Gemini) ----
    gemini_api_keys: list[str] = field(default_factory=list)
    gemini_model: str = "gemini-2.0-flash"
    max_agent_steps: int = 10

    # ---- output ----
    output_dir: str = "reports"
    screenshot_dir: str = "reports/screenshots"

    @classmethod
    def load(cls, **overrides) -> "Config":
        _load_dotenv()
        cfg = cls()
        cfg.gemini_api_keys = _collect_gemini_keys()
        cfg.gemini_model = os.environ.get("GEMINI_MODEL") or cfg.gemini_model
        for key, value in overrides.items():
            if value is not None and hasattr(cfg, key):
                setattr(cfg, key, value)
        Path(cfg.output_dir).mkdir(parents=True, exist_ok=True)
        Path(cfg.screenshot_dir).mkdir(parents=True, exist_ok=True)
        return cfg
