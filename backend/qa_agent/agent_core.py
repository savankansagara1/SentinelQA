"""Agent Core — 100% AI-driven observe->think->act QA controller with multi-key rotation."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from .ai.key_pool import AIServiceUnavailableError, GeminiKeyPool
from .ai.vision import analyze_screenshot
from .config import Config
from .models import Category, Evidence, Issue, PageResult, Severity, TraceStep
from .tools import ToolSession

EventCallback = Callable[[str, str, dict[str, Any]], None]

_AGENT_SYSTEM_PROMPT = """\
You are a senior QA engineer testing a live web page using browser inspection tools.
Follow an observe -> think -> act loop:
1. First call `get_dom_inventory` to understand the page structure.
2. Call functional tools (`check_links`, `check_images`, `probe_buttons`, `fill_forms`) to gather facts.
3. Capture and inspect `desktop` and `mobile` (and `tablet` if configured) viewports using
   `set_viewport`, `screenshot`, `measure_layout`, and `analyze_vision`.
4. Stay within your step budget. Once you have gathered enough facts and vision findings,
   stop calling tools and provide a concise summary.

Never invent URLs or facts. Trust only tool outputs and vision findings.
"""

_SYNTHESIS_PROMPT = """\
You are a senior QA lead. Given the raw tool facts and Gemini Vision findings for {page_url},
produce a DEDUPLICATED, PRIORITIZED list of real defects.

Severity rubric:
- Critical: site/page is unusable, core flow completely blocked, or major content obscured
- High: major feature broken (404 link, broken image, JS error on click, severe mobile overflow/overlap)
- Medium: noticeable functional/visual/responsive/contrast issue that does not completely block users
- Low: minor accessibility or cosmetic nit (missing alt text, tiny tap target, missing H1/lang)

Raw tool facts:
{facts_json}

Vision findings:
{vision_json}

Return ONLY a JSON array (empty array [] if no issues). Each object must have:
{{
  "type": "short_snake_case_type",
  "title": "concise issue title",
  "category": "Functional|Visual|Responsive|Accessibility|Structure|Content",
  "severity": "Critical|High|Medium|Low",
  "description": "objective description of what was observed",
  "explanation": "why this matters to users (1-2 sentences)",
  "suggested_fix": "concrete HTML/CSS/JS fix (1-2 sentences)",
  "selector": "optional CSS selector or null",
  "viewport": "desktop|tablet|mobile",
  "confidence": 0.9
}}
"""


def _emit(on_event: EventCallback | None, kind: str, message: str, data: dict | None = None) -> None:
    if on_event is None:
        return
    try:
        on_event(kind, message, data or {})
    except Exception:
        pass


def _summarize_tool_result(tool_name: str, result: dict[str, Any]) -> tuple[str, str]:
    if "error" in result and result["error"]:
        return f"Error: {result['error']}", "error"
    if tool_name == "get_dom_inventory":
        c = result.get("counts", {})
        return (
            f"title={result.get('title')!r}, {c.get('links', 0)} links, "
            f"{c.get('buttons', 0)} buttons, {c.get('forms', 0)} forms, {c.get('images', 0)} images",
            "ok",
        )
    if tool_name == "check_links":
        broken = len(result.get("broken_links", []))
        empty = len(result.get("empty_or_hash_links", []))
        return f"checked {result.get('checked_count', 0)} links: {broken} broken, {empty} empty/#", (
            "warn" if (broken or empty) else "ok"
        )
    if tool_name == "check_images":
        broken = len(result.get("broken_images", []))
        no_alt = len(result.get("missing_alt_images", []))
        return f"{result.get('total_images', 0)} images: {broken} broken, {no_alt} missing alt", (
            "warn" if (broken or no_alt) else "ok"
        )
    if tool_name == "probe_buttons":
        res = result.get("clicked_results", [])
        errs = sum(1 for r in res if r.get("outcome") in ("js_error", "click_failed", "no_effect"))
        return f"{result.get('total_buttons', 0)} buttons, {len(res)} probed, {errs} issues", (
            "warn" if errs else "ok"
        )
    if tool_name == "fill_forms":
        forms = result.get("forms", [])
        no_sub = sum(1 for f in forms if not f.get("has_submit"))
        return f"{len(forms)} form(s), {no_sub} missing submit", ("warn" if no_sub else "ok")
    if tool_name == "set_viewport":
        return f"viewport={result.get('viewport')} ({result.get('width')}x{result.get('height')})", "ok"
    if tool_name == "screenshot":
        return f"captured {result.get('viewport')} screenshot", "ok"
    if tool_name == "measure_layout":
        ov = result.get("overflow_px", 0)
        ol = len(result.get("overlaps", []))
        lc = len(result.get("low_contrast_samples", []))
        return f"overflow={ov}px, overlaps={ol}, low_contrast={lc}", (
            "warn" if (ov > 2 or ol or lc) else "ok"
        )
    if tool_name == "analyze_vision":
        cnt = result.get("issues_found", 0)
        return f"vision found {cnt} visual defect(s) on {result.get('viewport')}", (
            "warn" if cnt else "ok"
        )
    return json.dumps(result)[:140], "ok"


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
        return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
    except Exception:
        return []


def _parse_severity(val: Any) -> Severity:
    s = str(val or "Medium").strip().lower()
    for sev in Severity:
        if sev.value.lower() == s:
            return sev
    return Severity.MEDIUM


def _parse_category(val: Any) -> Category:
    c = str(val or "Functional").strip().lower()
    for cat in Category:
        if cat.value.lower() == c:
            return cat
    return Category.FUNCTIONAL


def _synthesize_issues(
    session: ToolSession,
    vision_issues: list[Issue],
    pool: GeminiKeyPool,
) -> list[Issue]:
    """Use Gemini to deduplicate, categorize, and explain all findings."""
    vision_payload = [
        {
            "title": i.title,
            "category": i.category.value,
            "severity": i.severity.value,
            "description": i.description,
            "explanation": i.explanation,
            "suggested_fix": i.suggested_fix,
            "viewport": (i.evidence.extra or {}).get("viewport", "desktop"),
            "confidence": i.confidence,
        }
        for i in vision_issues
    ]

    prompt = _SYNTHESIS_PROMPT.format(
        page_url=session.page_url,
        facts_json=json.dumps(session.facts, default=str)[:14000],
        vision_json=json.dumps(vision_payload, default=str)[:6000],
    )

    def _call(genai, model_name: str):
        model = genai.GenerativeModel(model_name)
        return model.generate_content(prompt, request_options={"timeout": 25})

    response = pool.run_with_rotation(_call)
    items = _parse_json_array(getattr(response, "text", "") or "")

    issues: list[Issue] = []
    for item in items:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        vp = str(item.get("viewport") or "desktop").lower()
        shot = session.screenshots.get(vp) or session.screenshots.get("desktop")
        try:
            conf = float(item.get("confidence", 0.85))
        except Exception:
            conf = 0.85
        issues.append(
            Issue(
                type=str(item.get("type") or "ai_finding").strip(),
                title=title,
                category=_parse_category(item.get("category")),
                severity=_parse_severity(item.get("severity")),
                description=str(item.get("description") or "").strip(),
                explanation=str(item.get("explanation") or "").strip(),
                suggested_fix=str(item.get("suggested_fix") or "").strip(),
                page_url=session.page_url,
                evidence=Evidence(
                    screenshot=shot,
                    selector=item.get("selector"),
                    extra={"viewport": vp},
                ),
                source="ai_vision" if "vision" in str(item.get("type", "")).lower() or vp in title.lower() else "ai",
                confidence=max(0.0, min(1.0, conf)),
            )
        )

    issues.sort(key=lambda i: i.severity.rank)
    return issues


def inspect_page(
    page,
    page_result: PageResult,
    inventory: dict,
    cfg: Config,
    on_event: EventCallback | None = None,
) -> str:
    """Inspect a loaded page with the pure Gemini AI agent (multi-key rotation, no fallback)."""
    pool = GeminiKeyPool(cfg.gemini_api_keys, cfg.gemini_model)
    if not pool.has_keys:
        raise AIServiceUnavailableError(
            "AI service is unavailable: no Gemini API keys configured. "
            "Please add GEMINI_API_KEYS to .env and try again later."
        )

    session = ToolSession(page, page_result.url, cfg)
    session.raw_inventory = inventory
    vision_issues: list[Issue] = []

    def get_dom_inventory() -> dict:
        """Inspect DOM structure, headings, links, buttons, forms, and images."""
        return session.get_dom_inventory()

    def check_links() -> dict:
        """Check all links on the page for empty/# hrefs and HTTP status codes."""
        return session.check_links()

    def check_images() -> dict:
        """Check all images for load failures (naturalWidth=0) and missing alt text."""
        return session.check_images()

    def probe_buttons() -> dict:
        """Safely click non-destructive buttons and report DOM/network/JS error facts."""
        return session.probe_buttons()

    def fill_forms() -> dict:
        """Inspect forms and safely fill non-submit inputs without submitting."""
        return session.fill_forms()

    def set_viewport(name: str) -> dict:
        """Resize the browser viewport. name must be 'desktop', 'tablet', or 'mobile'."""
        return session.set_viewport(name)

    def screenshot(name: str) -> dict:
        """Capture a full-page screenshot for the given viewport label (e.g. 'desktop', 'mobile')."""
        return session.screenshot(name)

    def measure_layout() -> dict:
        """Measure horizontal overflow, element overlaps, tiny tap targets, and low contrast."""
        return session.measure_layout()

    def analyze_vision(viewport: str) -> dict:
        """Run Gemini Vision on the screenshot for the given viewport ('desktop', 'tablet', or 'mobile')."""
        if viewport not in session.screenshots:
            session.set_viewport(viewport)
            session.screenshot(viewport)
            _emit(on_event, "screenshot", f"Captured {viewport} screenshot", {
                "url": session.page_url,
                "viewport": viewport,
                "path": session.screenshots.get(viewport),
            })
        shot_path = session.screenshots[viewport]
        layout_facts = session.facts.get("layouts", {}).get(viewport)
        found = analyze_screenshot(
            shot_path, session.page_url, viewport, cfg, layout_facts, key_pool=pool
        )
        vision_issues.extend(found)
        return {
            "viewport": viewport,
            "issues_found": len(found),
            "issues": [
                {"title": i.title, "severity": i.severity.value, "description": i.description}
                for i in found
            ],
        }

    tool_map = {
        "get_dom_inventory": get_dom_inventory,
        "check_links": check_links,
        "check_images": check_images,
        "probe_buttons": probe_buttons,
        "fill_forms": fill_forms,
        "set_viewport": set_viewport,
        "screenshot": screenshot,
        "measure_layout": measure_layout,
        "analyze_vision": analyze_vision,
    }

    def _run_chat_loop(genai, model_name: str) -> None:
        from google.generativeai import protos

        model = genai.GenerativeModel(
            model_name=model_name,
            tools=list(tool_map.values()),
            system_instruction=_AGENT_SYSTEM_PROMPT,
        )
        chat = model.start_chat(enable_automatic_function_calling=False)
        prompt = (
            f"Perform a thorough QA inspection of this page: {session.page_url}\n"
            f"Configured viewports: {[v[0] for v in cfg.viewports]}.\n"
            f"Max tool calls allowed: {cfg.max_agent_steps}. Start by inspecting the DOM inventory."
        )
        response = chat.send_message(prompt, request_options={"timeout": 25})

        step = 1
        while step <= cfg.max_agent_steps:
            parts = response.candidates[0].content.parts if response.candidates else []
            fn_calls = [
                p.function_call
                for p in parts
                if getattr(p, "function_call", None) and p.function_call.name
            ]
            thought_text = " ".join(
                p.text.strip() for p in parts if getattr(p, "text", None) and p.text.strip()
            )
            if not fn_calls:
                break

            response_parts = []
            for fc in fn_calls:
                if step > cfg.max_agent_steps:
                    break
                tname = fc.name
                targs = dict(fc.args) if fc.args else {}
                _emit(on_event, "tool", f"Agent calling {tname}", {
                    "url": session.page_url, "tool": tname, "args": targs, "step": step,
                })

                fn = tool_map.get(tname)
                if fn is None:
                    res = {"error": f"Unknown tool: {tname}"}
                else:
                    try:
                        res = fn(**targs)
                    except AIServiceUnavailableError:
                        raise
                    except Exception as exc:
                        res = {"error": str(exc)[:200]}

                summary, status = _summarize_tool_result(tname, res)
                reason = thought_text[:220] if thought_text else f"Agent invoked {tname}"
                page_result.trace.append(TraceStep(
                    step=step,
                    page_url=session.page_url,
                    tool=tname,
                    args=targs,
                    reason=reason,
                    result_summary=summary,
                    status=status,
                ))
                _emit(on_event, "trace", f"{tname}: {summary}", {
                    "step": step,
                    "url": session.page_url,
                    "tool": tname,
                    "reason": reason,
                    "result_summary": summary,
                    "status": status,
                })
                if tname == "screenshot" and res.get("path"):
                    _emit(on_event, "screenshot", f"Captured {res.get('viewport')} screenshot", {
                        "url": session.page_url,
                        "viewport": res.get("viewport"),
                        "path": res.get("path"),
                    })

                response_parts.append(
                    protos.Part(
                        function_response=protos.FunctionResponse(
                            name=tname,
                            response={"result": res},
                        )
                    )
                )
                step += 1

            if not response_parts:
                break
            response = chat.send_message(response_parts, request_options={"timeout": 25})

    pool.run_with_rotation(_run_chat_loop)

    # Guarantee all configured viewports have screenshots and desktop/mobile have Vision inspection
    for vp_name, _, _ in cfg.viewports:
        if vp_name not in session.screenshots:
            session.set_viewport(vp_name)
            shot = session.screenshot(vp_name)
            _emit(on_event, "screenshot", f"Captured {vp_name} screenshot", {
                "url": session.page_url, "viewport": vp_name, "path": shot.get("path"),
            })
        if vp_name in ("desktop", "mobile") and not any(
            t.tool == "analyze_vision" and t.args.get("viewport") == vp_name
            for t in page_result.trace
        ):
            res = analyze_vision(vp_name)
            summary, status = _summarize_tool_result("analyze_vision", res)
            step_num = len(page_result.trace) + 1
            page_result.trace.append(TraceStep(
                step=step_num,
                page_url=session.page_url,
                tool="analyze_vision",
                args={"viewport": vp_name},
                reason=f"Ensure visual inspection of {vp_name} screenshot",
                result_summary=summary,
                status=status,
            ))
            _emit(on_event, "trace", f"analyze_vision: {summary}", {
                "step": step_num, "url": session.page_url, "tool": "analyze_vision",
                "reason": f"Visual inspection of {vp_name}", "result_summary": summary, "status": status,
            })

    if cfg.viewports:
        session.set_viewport(cfg.viewports[0][0])

    issues = _synthesize_issues(session, vision_issues, pool)
    page_result.checks.extend(session.checks)
    page_result.issues.extend(issues)
    page_result.screenshots.update(session.screenshots)

    for issue in issues:
        _emit(on_event, "issue", issue.title, {
            "id": issue.id,
            "severity": issue.severity.value,
            "category": issue.category.value,
            "title": issue.title,
            "source": issue.source,
            "page_url": page_result.url,
        })

    return f"gemini ({cfg.gemini_model})"
