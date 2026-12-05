"""Professional executive PDF report generator using Playwright Chromium."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Template
from playwright.sync_api import sync_playwright

from ..inspector import safe_filename
from ..models import RunResult
from .html_report import _build_context


def write_pdf(run: RunResult, cfg) -> str:
    """Render a print-optimized executive QA report and export it as an A4 PDF."""
    ctx = _build_context(run)
    html = Template(_PDF_TEMPLATE).render(**ctx)

    name = f"qa_report_{safe_filename(run.start_url)}.pdf"
    path = str(Path(cfg.output_dir) / name)

    header_html = (
        '<div style="font-size:8px;color:#64748b;width:100%;padding:0 14mm;'
        'display:flex;justify-content:space-between;font-family:system-ui,sans-serif;">'
        '<span>SentinelQA — Autonomous AI Visual QA Report</span>'
        f'<span>{run.start_url[:65]}</span>'
        '</div>'
    )
    footer_html = (
        '<div style="font-size:8px;color:#64748b;width:100%;padding:0 14mm;'
        'display:flex;justify-content:space-between;font-family:system-ui,sans-serif;">'
        '<span>Confidential QA Assessment</span>'
        '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span>'
        '</div>'
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            page.pdf(
                path=path,
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template=header_html,
                footer_template=footer_html,
                margin={"top": "18mm", "bottom": "18mm", "left": "12mm", "right": "12mm"},
            )
        finally:
            browser.close()

    return path


_PDF_TEMPLATE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>QA Report — {{ start_url }}</title>
<style>
  :root {
    --crit: #dc2626; --high: #ea580c; --med: #d97706; --low: #64748b;
    --ok: #059669; --ink: #0f172a; --muted: #475569; --line: #e2e8f0;
    --brand: #4f46e5;
  }
  * { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body {
    margin: 0; font-family: "Segoe UI", system-ui, -apple-system, Roboto, sans-serif;
    color: var(--ink); background: #fff; font-size: 11px; line-height: 1.45;
  }
  .cover-banner {
    background: #0b1120; color: #fff; padding: 22px 24px; border-radius: 10px;
    margin-bottom: 16px;
  }
  .cover-eyebrow {
    font-size: 9px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em;
    color: #818cf8; margin-bottom: 4px;
  }
  .cover-banner h1 { margin: 0 0 6px; font-size: 20px; font-weight: 800; }
  .cover-meta { font-size: 10px; color: #cbd5e1; word-break: break-all; }

  .exec-row {
    display: flex; gap: 14px; align-items: stretch; margin-bottom: 16px;
  }
  .score-box {
    width: 140px; border: 1px solid var(--line); border-radius: 10px; padding: 12px;
    text-align: center; background: #f8fafc; flex-shrink: 0;
  }
  .score-val { font-size: 28px; font-weight: 800; color: var(--ink); line-height: 1.1; }
  .score-lbl { font-size: 9px; text-transform: uppercase; color: var(--muted); font-weight: 700; }
  .verdict-box {
    flex: 1; border: 1px solid var(--line); border-radius: 10px; padding: 12px 16px;
    background: #f8fafc;
  }
  .verdict-title { font-size: 15px; font-weight: 800; margin-bottom: 4px; }
  .kpi-grid {
    display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; margin-bottom: 18px;
  }
  .kpi {
    border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; text-align: center;
  }
  .kpi .n { font-size: 16px; font-weight: 800; }
  .kpi .l { font-size: 8.5px; color: var(--muted); text-transform: uppercase; font-weight: 700; }

  h2 {
    font-size: 13px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;
    color: var(--ink); border-bottom: 2px solid var(--line); padding-bottom: 4px;
    margin: 18px 0 10px;
  }

  .issue {
    border: 1px solid var(--line); border-left: 4px solid var(--med);
    border-radius: 8px; padding: 10px 12px; margin-bottom: 10px;
    break-inside: avoid; page-break-inside: avoid;
  }
  .issue.critical { border-left-color: var(--crit); }
  .issue.high { border-left-color: var(--high); }
  .issue.medium { border-left-color: var(--med); }
  .issue.low { border-left-color: var(--low); }

  .issue-head { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
  .pill {
    display: inline-block; padding: 1px 7px; border-radius: 999px;
    font-size: 8.5px; font-weight: 700; color: #fff; text-transform: uppercase;
  }
  .pill.critical { background: var(--crit); }
  .pill.high { background: var(--high); }
  .pill.medium { background: var(--med); }
  .pill.low { background: var(--low); }
  .issue-title { font-size: 12px; font-weight: 700; }
  .issue-cat { margin-left: auto; font-size: 9.5px; color: var(--muted); font-weight: 600; }
  .meta { font-size: 9.5px; color: var(--muted); margin-bottom: 5px; word-break: break-all; }
  .block { margin: 4px 0; }
  .fix {
    background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 6px;
    padding: 6px 9px; margin-top: 5px;
  }
  .shot { margin-top: 7px; }
  .shot img {
    max-width: 100%; max-height: 210px; object-fit: contain;
    border: 1px solid var(--line); border-radius: 6px;
  }

  .page-block {
    border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px;
    margin-bottom: 12px; break-inside: avoid; page-break-inside: avoid;
  }
  table { width: 100%; border-collapse: collapse; margin-top: 6px; font-size: 9.5px; }
  th, td { text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--line); }
  th { color: var(--muted); font-weight: 700; }
  code { background: #f1f5f9; padding: 1px 4px; border-radius: 3px; font-size: 9.5px; }
</style>
</head>
<body>
  <div class="cover-banner">
    <div class="cover-eyebrow">SentinelQA · Autonomous AI Visual &amp; Functional QA</div>
    <h1>Executive Quality Assurance Report</h1>
    <div class="cover-meta">
      Target: {{ start_url }} &nbsp;|&nbsp; Generated: {{ generated }} &nbsp;|&nbsp; Engine: {{ ai_provider }}
    </div>
  </div>

  <div class="exec-row">
    <div class="score-box">
      <div class="score-val">{{ score }}<span style="font-size:13px;color:#64748b">/100</span></div>
      <div class="score-lbl">Health Score</div>
    </div>
    <div class="verdict-box">
      <div class="verdict-title">{{ verdict }}</div>
      <div class="meta">
        Severity Breakdown:
        <strong>{{ by_sev['Critical'] }}</strong> Critical &middot;
        <strong>{{ by_sev['High'] }}</strong> High &middot;
        <strong>{{ by_sev['Medium'] }}</strong> Medium &middot;
        <strong>{{ by_sev['Low'] }}</strong> Low
      </div>
      <div class="block" style="color:var(--muted)">
        This report summarizes automated browser inspection, multi-viewport visual analysis,
        and functional verification performed by the AI QA Agent.
      </div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="n">{{ total }}</div><div class="l">Total Checks</div></div>
    <div class="kpi"><div class="n" style="color:var(--ok)">{{ passed }}</div><div class="l">Passed</div></div>
    <div class="kpi"><div class="n" style="color:var(--crit)">{{ failed }}</div><div class="l">Failed</div></div>
    <div class="kpi"><div class="n" style="color:var(--med)">{{ warned }}</div><div class="l">Warnings</div></div>
    <div class="kpi"><div class="n">{{ pages|length }}</div><div class="l">Pages Tested</div></div>
  </div>

  <h2>Prioritized Findings ({{ issues|length }})</h2>
  {% for i in issues %}
  <div class="issue {{ i.sev_class }}">
    <div class="issue-head">
      <span class="pill {{ i.sev_class }}">{{ i.severity }}</span>
      <span class="issue-title">{{ i.title }}</span>
      <span class="issue-cat">{{ i.category }} · {{ i.confidence }}% conf.</span>
    </div>
    <div class="meta">
      Page: {{ i.page_url }}{% if i.selector %} &middot; Element: <code>{{ i.selector }}</code>{% endif %}
    </div>
    {% if i.description %}<div class="block">{{ i.description }}</div>{% endif %}
    {% if i.explanation %}<div class="block"><strong>Why it matters:</strong> {{ i.explanation }}</div>{% endif %}
    {% if i.fix %}<div class="fix"><strong>Suggested fix:</strong> {{ i.fix }}</div>{% endif %}
    {% if i.shot %}<div class="shot"><img src="{{ i.shot }}" alt="Evidence"></div>{% endif %}
  </div>
  {% else %}
  <p>No issues detected.</p>
  {% endfor %}

  <h2>Pages &amp; Agent Trace ({{ pages|length }})</h2>
  {% for p in pages %}
  <div class="page-block">
    <div style="font-weight:700;font-size:11.5px">{{ p.title or '(no title)' }}</div>
    <div class="meta">{{ p.url }} &mdash; {{ p.total }} checks, {{ p.failed }} failed, {{ p.warned }} warnings, {{ p.issues }} issues</div>
    {% if p.trace %}
    <table>
      <thead>
        <tr><th>#</th><th>Tool</th><th>Reasoning</th><th>Result</th></tr>
      </thead>
      <tbody>
        {% for t in p.trace %}
        <tr>
          <td>{{ t.step }}</td>
          <td><code>{{ t.tool }}</code></td>
          <td>{{ t.reason }}</td>
          <td>{{ t.summary }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% endif %}
  </div>
  {% endfor %}
</body>
</html>
"""
