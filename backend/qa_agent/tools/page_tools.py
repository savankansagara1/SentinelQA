"""Deterministic QA tools — each returns structured FACTS, never verdicts."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urljoin

import httpx
from playwright.sync_api import Page

from ..config import Config
from ..inspector import capture_screenshot, run_inventory, summarize_inventory
from ..js_snippets import BOXES_JS, CONTRAST_JS, OVERFLOW_JS
from ..models import Category, Check, CheckStatus

_DESTRUCTIVE = (
    "delete", "remove", "logout", "log out", "sign out", "buy", "purchase",
    "pay", "checkout", "confirm", "unsubscribe", "cancel", "reset",
)
_BUTTON_SELECTOR = "button, input[type=button], input[type=submit], [role=button]"


def _looks_destructive(text: str) -> bool:
    t = (text or "").lower()
    return any(word in t for word in _DESTRUCTIVE)


def _check_one_url(url: str, timeout: float) -> tuple[str, int | None, str | None]:
    headers = {"User-Agent": "AI-QA-Agent/2.0"}
    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            verify=False,
            headers=headers,
        ) as client:
            resp = client.head(url)
            if resp.status_code in (403, 405) or resp.status_code >= 500:
                resp = client.get(url)
            return (url, resp.status_code, None)
    except Exception as e:
        return (url, None, str(e)[:150])


def _overlap_area(a: dict, b: dict) -> int:
    left = max(a["x"], b["x"])
    top = max(a["y"], b["y"])
    right = min(a["x"] + a["width"], b["x"] + b["width"])
    bottom = min(a["y"] + a["height"], b["y"] + b["height"])
    if right <= left or bottom <= top:
        return 0
    return (right - left) * (bottom - top)


def _value_for_field(field_type: str) -> str:
    return {
        "email": "test@example.com",
        "tel": "1234567890",
        "number": "42",
        "url": "https://example.com",
        "password": "Test1234!",
        "search": "test",
        "date": "2026-01-01",
    }.get((field_type or "text").lower(), "test input")


class ToolSession:
    """Holds live Playwright page state and collects facts + objective checks."""

    def __init__(self, page: Page, page_url: str, cfg: Config):
        self.page = page
        self.page_url = page_url
        self.cfg = cfg
        self.current_viewport = cfg.viewports[0][0] if cfg.viewports else "desktop"
        self.raw_inventory: dict | None = None
        self.screenshots: dict[str, str] = {}
        self.checks: list[Check] = []
        self.facts: dict[str, Any] = {}

    def _ensure_inventory(self) -> dict:
        if self.raw_inventory is None:
            self.raw_inventory = run_inventory(self.page)
        return self.raw_inventory

    # ------------------------------------------------------------------
    # 1. navigate(url)
    # ------------------------------------------------------------------
    def navigate(self, url: str) -> dict:
        """Navigate the browser to a URL and report load facts."""
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=self.cfg.nav_timeout_ms)
            try:
                self.page.wait_for_load_state("load", timeout=5000)
            except Exception:
                pass
            self.page_url = self.page.url
            self.raw_inventory = None
            return {
                "ok": True,
                "url": url,
                "final_url": self.page.url,
                "title": self.page.title(),
                "error": None,
            }
        except Exception as e:
            return {
                "ok": False,
                "url": url,
                "final_url": self.page.url,
                "title": "",
                "error": str(e)[:200],
            }

    # ------------------------------------------------------------------
    # 2. get_dom_inventory()
    # ------------------------------------------------------------------
    def get_dom_inventory(self) -> dict:
        """Inspect DOM structure, headings, links, buttons, forms, and images."""
        inv = self._ensure_inventory()
        h1s = [h for h in inv.get("headings", []) if h.get("level") == 1]
        title = (inv.get("title") or "").strip()
        lang = inv.get("lang")
        has_vp = bool(inv.get("hasViewportMeta"))

        self.checks.extend([
            Check(
                name="Page has a <title>",
                category=Category.STRUCTURE,
                status=CheckStatus.PASS if title else CheckStatus.FAIL,
                page_url=self.page_url,
                detail=repr(title) if title else "missing",
            ),
            Check(
                name="Page has a main H1 heading",
                category=Category.STRUCTURE,
                status=CheckStatus.PASS if len(h1s) >= 1 else CheckStatus.WARN,
                page_url=self.page_url,
                detail=f"found {len(h1s)} H1(s)",
            ),
            Check(
                name="Page declares a language (<html lang>)",
                category=Category.ACCESSIBILITY,
                status=CheckStatus.PASS if lang else CheckStatus.WARN,
                page_url=self.page_url,
                detail=f"lang={lang!r}",
            ),
            Check(
                name="Page has a responsive viewport meta tag",
                category=Category.RESPONSIVE,
                status=CheckStatus.PASS if has_vp else CheckStatus.FAIL,
                page_url=self.page_url,
                detail=inv.get("viewportContent") or "missing",
            ),
        ])

        summary = {
            "url": inv.get("url", self.page_url),
            "title": title,
            "lang": lang,
            "has_viewport_meta": has_vp,
            "viewport_content": inv.get("viewportContent"),
            "h1_count": len(h1s),
            "counts": summarize_inventory(inv),
            "headings": inv.get("headings", [])[:10],
            "buttons_sample": [
                {"text": b.get("text"), "type": b.get("type"), "visible": b.get("visible")}
                for b in inv.get("buttons", [])[:15]
            ],
            "forms_sample": [
                {"fields": len(f.get("fields", [])), "submitCount": f.get("submitCount", 0)}
                for f in inv.get("forms", [])[:10]
            ],
        }
        self.facts["inventory"] = summary
        return summary

    # ------------------------------------------------------------------
    # 3. check_links()
    # ------------------------------------------------------------------
    def check_links(self) -> dict:
        """Check all links for empty/hash hrefs and HTTP reachability."""
        inv = self._ensure_inventory()
        empty_or_hash: list[dict] = []
        targets: dict[str, dict] = {}

        for link in inv.get("links", []):
            href = (link.get("href") or "").strip()
            if href in ("", "#") and link.get("visible"):
                empty_or_hash.append({
                    "text": link.get("text") or "(no text)",
                    "href": href,
                    "selector": link.get("selector"),
                })
                self.checks.append(Check(
                    name=f"Link has a destination: '{link.get('text') or href}'",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.FAIL,
                    page_url=self.page_url,
                    detail=f"href='{href}'",
                ))
                continue

            if not href or href.startswith(("mailto:", "tel:", "javascript:")):
                continue

            absolute = urljoin(self.page_url, link.get("resolvedHref") or href)
            if absolute.startswith(("http://", "https://")):
                targets.setdefault(absolute, link)

        results: dict[str, tuple[int | None, str | None]] = {}
        if targets:
            with ThreadPoolExecutor(max_workers=self.cfg.link_check_concurrency) as pool:
                for u, status, err in pool.map(
                    lambda target: _check_one_url(target, self.cfg.link_check_timeout),
                    list(targets),
                ):
                    results[u] = (status, err)

        broken: list[dict] = []
        ok_count = 0
        for u, link in targets.items():
            status, err = results[u]
            ok = status is not None and status < 400
            self.checks.append(Check(
                name=f"Link reachable: {u}",
                category=Category.FUNCTIONAL,
                status=CheckStatus.PASS if ok else CheckStatus.FAIL,
                page_url=self.page_url,
                detail=f"HTTP {status}" if status is not None else f"Error: {err}",
            ))
            if ok:
                ok_count += 1
            else:
                broken.append({
                    "url": u,
                    "status": status,
                    "error": err,
                    "text": link.get("text"),
                    "selector": link.get("selector"),
                })

        fact = {
            "total_links": len(inv.get("links", [])),
            "checked_count": len(targets),
            "ok_count": ok_count,
            "empty_or_hash_links": empty_or_hash,
            "broken_links": broken,
        }
        self.facts["links"] = fact
        return fact

    # ------------------------------------------------------------------
    # 4. check_images()
    # ------------------------------------------------------------------
    def check_images(self) -> dict:
        """Inspect images for load failures (naturalWidth=0) and missing alt text."""
        inv = self._ensure_inventory()
        broken: list[dict] = []
        missing_alt: list[dict] = []
        ok_count = 0

        for img in inv.get("images", []):
            src = img.get("src") or ""
            is_broken = bool(src) and img.get("naturalWidth", 0) == 0
            self.checks.append(Check(
                name=f"Image loads: {src or '(no src)'}",
                category=Category.CONTENT,
                status=CheckStatus.FAIL if is_broken else CheckStatus.PASS,
                page_url=self.page_url,
                detail="naturalWidth=0 (did not load)" if is_broken else "loaded OK",
            ))
            if is_broken:
                broken.append({
                    "src": src,
                    "resolvedSrc": urljoin(self.page_url, src),
                    "selector": img.get("selector"),
                    "box": img.get("box"),
                })
            else:
                ok_count += 1

            has_alt = bool(img.get("hasAltAttr"))
            if not has_alt:
                missing_alt.append({
                    "src": src,
                    "resolvedSrc": urljoin(self.page_url, src),
                    "selector": img.get("selector"),
                })
            self.checks.append(Check(
                name=f"Image has alt text: {src or '(no src)'}",
                category=Category.ACCESSIBILITY,
                status=CheckStatus.PASS if has_alt else CheckStatus.WARN,
                page_url=self.page_url,
                detail="alt present" if has_alt else "missing alt attribute",
            ))

        fact = {
            "total_images": len(inv.get("images", [])),
            "ok_count": ok_count,
            "broken_images": broken,
            "missing_alt_images": missing_alt,
        }
        self.facts["images"] = fact
        return fact

    # ------------------------------------------------------------------
    # 5. probe_buttons()
    # ------------------------------------------------------------------
    def probe_buttons(self) -> dict:
        """Safely click non-destructive buttons and observe DOM/network/JS effects."""
        inv = self._ensure_inventory()
        buttons = inv.get("buttons", [])

        console_errors: list[str] = []
        self.page.on(
            "console",
            lambda m: console_errors.append(m.text) if m.type == "error" else None,
        )
        self.page.on("pageerror", lambda e: console_errors.append(str(e)))
        self.page.on("dialog", lambda d: d.dismiss())
        request_count = {"n": 0}
        self.page.on("request", lambda r: request_count.__setitem__("n", request_count["n"] + 1))

        no_label: list[dict] = []
        skipped_destructive: list[str] = []
        clicked_results: list[dict] = []

        for i, btn in enumerate(buttons):
            label = (btn.get("text") or "").strip()
            if not label:
                no_label.append({"index": i, "selector": btn.get("selector")})
                self.checks.append(Check(
                    name=f"Button #{i + 1} has a label",
                    category=Category.ACCESSIBILITY,
                    status=CheckStatus.WARN,
                    page_url=self.page_url,
                    detail="no text/aria-label",
                ))

            if _looks_destructive(label):
                skipped_destructive.append(label)
                continue

            if (
                not self.cfg.interaction_probe
                or btn.get("disabled")
                or not btn.get("visible")
                or (btn.get("type") or "").lower() == "submit"
            ):
                continue

            locator = self.page.locator(_BUTTON_SELECTOR).nth(i)
            url_before = self.page.url
            errors_before = len(console_errors)
            reqs_before = request_count["n"]
            try:
                html_before = self.page.evaluate("document.body.innerHTML.length")
            except Exception:
                html_before = 0

            try:
                locator.click(timeout=2000)
            except Exception as e:
                clicked_results.append({
                    "label": label or f"Button #{i + 1}",
                    "selector": btn.get("selector"),
                    "outcome": "click_failed",
                    "detail": str(e)[:120],
                })
                self.checks.append(Check(
                    name=f"Button clickable: '{label or i + 1}'",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.FAIL,
                    page_url=self.page_url,
                    detail="click failed",
                ))
                continue

            self.page.wait_for_timeout(300)

            if self.page.url != url_before:
                clicked_results.append({
                    "label": label or f"Button #{i + 1}",
                    "selector": btn.get("selector"),
                    "outcome": "navigated",
                    "detail": f"navigated to {self.page.url}",
                })
                self.checks.append(Check(
                    name=f"Button works: '{label or i + 1}'",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.PASS,
                    page_url=self.page_url,
                    detail="navigated to a new page",
                ))
                try:
                    self.page.go_back(wait_until="domcontentloaded", timeout=5000)
                except Exception:
                    pass
                continue

            if len(console_errors) > errors_before:
                err = console_errors[-1][:140]
                clicked_results.append({
                    "label": label or f"Button #{i + 1}",
                    "selector": btn.get("selector"),
                    "outcome": "js_error",
                    "detail": err,
                })
                self.checks.append(Check(
                    name=f"Button works: '{label or i + 1}'",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.FAIL,
                    page_url=self.page_url,
                    detail=f"JS error: {err}",
                ))
                continue

            try:
                html_after = self.page.evaluate("document.body.innerHTML.length")
            except Exception:
                html_after = html_before
            did_something = html_after != html_before or request_count["n"] > reqs_before
            if did_something:
                clicked_results.append({
                    "label": label or f"Button #{i + 1}",
                    "selector": btn.get("selector"),
                    "outcome": "dom_changed",
                    "detail": "DOM or network activity observed",
                })
                self.checks.append(Check(
                    name=f"Button works: '{label or i + 1}'",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.PASS,
                    page_url=self.page_url,
                    detail="caused a change on click",
                ))
            else:
                clicked_results.append({
                    "label": label or f"Button #{i + 1}",
                    "selector": btn.get("selector"),
                    "outcome": "no_effect",
                    "detail": "No DOM change, network request, or JS error",
                })
                self.checks.append(Check(
                    name=f"Button works: '{label or i + 1}'",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.WARN,
                    page_url=self.page_url,
                    detail="no visible effect on click",
                ))

        fact = {
            "total_buttons": len(buttons),
            "no_label_buttons": no_label,
            "skipped_destructive": skipped_destructive,
            "clicked_results": clicked_results,
        }
        self.facts["buttons"] = fact
        return fact

    # ------------------------------------------------------------------
    # 6. fill_forms()
    # ------------------------------------------------------------------
    def fill_forms(self) -> dict:
        """Inspect forms and safely type test values without submitting."""
        inv = self._ensure_inventory()
        forms_out: list[dict] = []
        skip = ("submit", "button", "hidden", "file", "checkbox", "radio", "image", "reset")

        for i, form in enumerate(inv.get("forms", [])):
            has_submit = form.get("submitCount", 0) > 0
            self.checks.append(Check(
                name=f"Form #{i + 1} has a submit control",
                category=Category.FUNCTIONAL,
                status=CheckStatus.PASS if has_submit else CheckStatus.FAIL,
                page_url=self.page_url,
                detail=f"{form.get('submitCount', 0)} submit control(s)" if has_submit else "no submit button",
            ))

            filled = 0
            total_fields = len(form.get("fields", []))
            if self.cfg.interaction_probe and total_fields > 0:
                form_loc = self.page.locator("form").nth(i)
                inputs = form_loc.locator("input, textarea")
                for j in range(inputs.count()):
                    el = inputs.nth(j)
                    ftype = (el.get_attribute("type") or "text").lower()
                    if ftype in skip:
                        continue
                    try:
                        el.fill(_value_for_field(ftype), timeout=1500)
                        filled += 1
                    except Exception:
                        pass
                self.checks.append(Check(
                    name=f"Form #{i + 1} accepts input",
                    category=Category.FUNCTIONAL,
                    status=CheckStatus.PASS if filled > 0 else CheckStatus.WARN,
                    page_url=self.page_url,
                    detail=f"typed test data into {filled}/{total_fields} field(s)",
                ))

            forms_out.append({
                "index": i,
                "selector": form.get("selector"),
                "fields_count": total_fields,
                "filled_count": filled,
                "has_submit": has_submit,
                "submit_count": form.get("submitCount", 0),
            })

        fact = {"total_forms": len(forms_out), "forms": forms_out}
        self.facts["forms"] = fact
        return fact

    # ------------------------------------------------------------------
    # 7. set_viewport(name)
    # ------------------------------------------------------------------
    def set_viewport(self, name: str) -> dict:
        """Resize the browser viewport to desktop, tablet, or mobile."""
        vp_map = {vp[0].lower(): vp for vp in self.cfg.viewports}
        defaults = {
            "desktop": ("desktop", 1366, 768),
            "tablet": ("tablet", 768, 1024),
            "mobile": ("mobile", 375, 667),
        }
        vp_name, width, height = vp_map.get(name.lower()) or defaults.get(
            name.lower(), ("desktop", 1366, 768)
        )
        self.page.set_viewport_size({"width": width, "height": height})
        self.page.wait_for_timeout(350)
        self.current_viewport = vp_name
        return {"viewport": vp_name, "width": width, "height": height}

    # ------------------------------------------------------------------
    # 8. screenshot(name)
    # ------------------------------------------------------------------
    def screenshot(self, name: str) -> dict:
        """Capture a full-page screenshot for the given viewport/label."""
        label = name or self.current_viewport
        path = capture_screenshot(self.page, self.cfg.screenshot_dir, self.page_url, label)
        self.screenshots[label] = path
        vp = self.page.viewport_size or {"width": 1366, "height": 768}
        return {
            "viewport": label,
            "path": path,
            "width": vp.get("width", 1366),
            "height": vp.get("height", 768),
        }

    # ------------------------------------------------------------------
    # 9. measure_layout()
    # ------------------------------------------------------------------
    def measure_layout(self) -> dict:
        """Measure overflow, element overlaps, tiny tap targets, and low-contrast text."""
        overflow_data = self.page.evaluate(OVERFLOW_JS)
        overflow_px = overflow_data.get("overflow", 0)
        inner_w = overflow_data.get("inner", 0)
        doc_w = overflow_data.get("docW", 0)
        vp = self.current_viewport

        self.checks.append(Check(
            name=f"No horizontal overflow at {vp} ({inner_w}px)",
            category=Category.RESPONSIVE,
            status=CheckStatus.PASS if overflow_px <= self.cfg.overlap_tolerance_px else CheckStatus.FAIL,
            page_url=self.page_url,
            detail=f"content {doc_w}px vs window {inner_w}px",
        ))

        boxes = (self.page.evaluate(BOXES_JS) or [])[:200]
        overlaps: list[dict] = []
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                shared = _overlap_area(a, b)
                if shared == 0:
                    continue
                smaller = min(a["width"] * a["height"], b["width"] * b["height"])
                if smaller == 0:
                    continue
                ratio = shared / smaller
                if 0.3 < ratio < 0.9:
                    overlaps.append({
                        "a_selector": a["selector"],
                        "b_selector": b["selector"],
                        "overlap_percent": int(ratio * 100),
                        "a_box": a,
                    })
                    if len(overlaps) >= 8:
                        break
            if len(overlaps) >= 8:
                break

        self.checks.append(Check(
            name=f"No overlapping elements ({vp})",
            category=Category.VISUAL,
            status=CheckStatus.PASS if not overlaps else CheckStatus.FAIL,
            page_url=self.page_url,
            detail="no significant overlaps found" if not overlaps else f"{len(overlaps)} overlap(s)",
        ))

        tiny_targets: list[dict] = []
        for box in boxes:
            if box.get("interactive") and box["width"] < 30 and box["height"] < 30:
                tiny_targets.append({
                    "selector": box["selector"],
                    "width": box["width"],
                    "height": box["height"],
                    "text": box.get("text", ""),
                    "box": box,
                })
                self.checks.append(Check(
                    name=f"Tap target big enough: {box['selector']}",
                    category=Category.ACCESSIBILITY,
                    status=CheckStatus.WARN,
                    page_url=self.page_url,
                    detail=f"{box['width']}x{box['height']}px",
                ))

        low_contrast = self.page.evaluate(CONTRAST_JS) if self.cfg.check_contrast else []

        fact = {
            "viewport": vp,
            "inner_width": inner_w,
            "scroll_width": doc_w,
            "overflow_px": overflow_px,
            "overflow_offenders": overflow_data.get("offenders", []),
            "overlaps": overlaps,
            "tiny_tap_targets": tiny_targets[:10],
            "low_contrast_samples": low_contrast[:8],
            "screenshot": self.screenshots.get(vp),
        }
        self.facts.setdefault("layouts", {})[vp] = fact
        return fact
