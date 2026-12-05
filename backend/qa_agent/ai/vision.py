"""Gemini Vision analyzer — perceives visual defects directly from screenshots."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import Config
from ..models import Category, Evidence, Issue, Severity
from .key_pool import GeminiKeyPool

_VISION_PROMPT = """\
You are a senior UI/UX & Visual QA engineer inspecting a full-page website screenshot.
Viewport: {viewport} ({width}x{height})
Page URL: {page_url}
Corroborating layout telemetry (use only as hints, trust what you SEE):
{telemetry}

Carefully inspect the screenshot and report ONLY real visual or layout defects you can clearly SEE:
- Overlapping text, buttons, badges, or cards
- Misaligned elements or broken grid/flex layout
- Non-responsive layout, horizontal overflow, or content cut off / off-screen
- Clipped text, cramped spacing, or unreadable typography
- Poor color contrast between text and background
- Broken image placeholders or missing visual assets

Do NOT report minor aesthetic preferences or things that look normal.
Assign severity using this rubric:
- Critical: page is unusable, major content completely obscured or broken
- High: obvious layout breakage, severe overlap, unreadable key text, or broken hero/media
- Medium: noticeable misalignment, cramped spacing, moderate contrast/overflow issue
- Low: minor cosmetic or subtle spacing nit

Return ONLY a JSON array (empty array [] if the page looks visually clean).
Each object must have:
{{
  "title": "short defect title",
  "description": "what is visually wrong and where",
  "explanation": "why this hurts users (1-2 sentences)",
  "suggested_fix": "concrete CSS/HTML fix (1-2 sentences)",
  "severity": "Critical|High|Medium|Low",
  "category": "Visual|Responsive|Accessibility|Content",
  "region": "where on the page, e.g. 'top navigation bar' or 'hero section'",
  "confidence": 0.85
}}
"""


def _parse_json_array(text: str) -> list[dict[str, Any]]:
    if not text:
        return []
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start == -1 or end == -1 or end < start:
        return []
    try:
        data = json.loads(cleaned[start : end + 1])
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []
    except Exception:
        return []


def _parse_severity(val: Any) -> Severity:
    s = str(val or "Medium").strip().lower()
    for sev in Severity:
        if sev.value.lower() == s:
            return sev
    return Severity.MEDIUM


def _parse_category(val: Any) -> Category:
    c = str(val or "Visual").strip().lower()
    for cat in Category:
        if cat.value.lower() == c:
            return cat
    return Category.VISUAL


def analyze_screenshot(
    screenshot_path: str,
    page_url: str,
    viewport: str,
    cfg: Config,
    layout_facts: dict | None = None,
    key_pool: GeminiKeyPool | None = None,
) -> list[Issue]:
    """Send a screenshot to Gemini Vision (rotating keys on failure) and return visual Issues."""
    path = Path(screenshot_path)
    if not path.exists():
        return []

    pool = key_pool or GeminiKeyPool(cfg.gemini_api_keys, cfg.gemini_model)

    telemetry_summary = {
        "overflow_px": (layout_facts or {}).get("overflow_px", 0),
        "overlaps_count": len((layout_facts or {}).get("overlaps", [])),
        "low_contrast_count": len((layout_facts or {}).get("low_contrast_samples", [])),
    }
    width = (layout_facts or {}).get("inner_width", 1366 if viewport == "desktop" else 375)
    height = 768 if viewport == "desktop" else (1024 if viewport == "tablet" else 667)

    prompt = _VISION_PROMPT.format(
        viewport=viewport,
        width=width,
        height=height,
        page_url=page_url,
        telemetry=json.dumps(telemetry_summary),
    )
    image_part = {"mime_type": "image/png", "data": path.read_bytes()}

    def _call(genai, model_name: str):
        model = genai.GenerativeModel(model_name)
        return model.generate_content([prompt, image_part], request_options={"timeout": 20})

    response = pool.run_with_rotation(_call)
    items = _parse_json_array(getattr(response, "text", "") or "")

    issues: list[Issue] = []
    for item in items[:8]:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:32] or "defect"
        region = str(item.get("region") or viewport).strip()
        try:
            conf = float(item.get("confidence", 0.8))
        except Exception:
            conf = 0.8
        issues.append(
            Issue(
                type=f"vision_{slug}",
                title=f"[{viewport}] {title}",
                category=_parse_category(item.get("category")),
                severity=_parse_severity(item.get("severity")),
                description=str(item.get("description") or "").strip(),
                explanation=str(item.get("explanation") or "").strip(),
                suggested_fix=str(item.get("suggested_fix") or "").strip(),
                page_url=page_url,
                evidence=Evidence(
                    screenshot=screenshot_path,
                    snippet=f"Region: {region}",
                    extra={"viewport": viewport, "region": region, "vision_model": cfg.gemini_model},
                ),
                source="ai_vision",
                confidence=max(0.0, min(1.0, conf)),
            )
        )
    return issues
