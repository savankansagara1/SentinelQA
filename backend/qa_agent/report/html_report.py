"""HTML report — a polished, self-contained QA report."""

from __future__ import annotations

import base64
from pathlib import Path

from jinja2 import Template

from ..models import RunResult, CheckStatus
from ..severity import health_score, verdict
from ..inspector import safe_filename


def _img_data_uri(path: str | None) -> str | None:
    if not path or not Path(path).exists():
        return None
    data = Path(path).read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _build_context(run: RunResult) -> dict:
    issues = []
    for issue in run.sorted_issues():
        ev = issue.evidence
        issues.append({
            "severity": issue.severity.value,
            "sev_class": issue.severity.value.lower(),
            "type": issue.type,
            "title": issue.title,
            "category": issue.category.value,
            "description": issue.description,
            "explanation": issue.explanation,
            "fix": issue.suggested_fix,
            "page_url": issue.page_url,
            "selector": ev.selector,
            "url": ev.url,
            "source": issue.source,
            "confidence": int(issue.confidence * 100),
            "shot": _img_data_uri(ev.screenshot),
        })

    pages = []
    for p in run.pages:
        shots = {name: _img_data_uri(path)
                 for name, path in p.screenshots.items()}
        pages.append({
            "url": p.url,
            "title": p.title,
            "loaded_ok": p.loaded_ok,
            "load_error": p.load_error,
            "inventory": p.inventory,
            "shots": {k: v for k, v in shots.items() if v},
            "total": len(p.checks),
            "failed": sum(1 for c in p.checks if c.status == CheckStatus.FAIL),
            "warned": sum(1 for c in p.checks if c.status == CheckStatus.WARN),
            "issues": len(p.issues),
            "trace": [
                {
                    "step": t.step,
                    "tool": t.tool,
                    "reason": t.reason,
                    "summary": t.result_summary,
                    "status": t.status,
                }
                for t in p.trace
            ],
        })

    return {
        "start_url": run.start_url,
        "generated": run.finished_at or run.started_at,
        "ai_provider": run.ai_provider,
        "verdict": verdict(run),
        "score": health_score(run),
        "total": run.total_checks,
        "passed": run.passed_checks,
        "failed": run.failed_checks,
        "warned": run.warned_checks,
        "by_sev": run.issues_by_severity,
        "issues": issues,
        "pages": pages,
    }


def write_html(run: RunResult, cfg) -> str:
    html = Template(_TEMPLATE).render(**_build_context(run))
    name = f"qa_report_{safe_filename(run.start_url)}.html"
    path = str(Path(cfg.output_dir) / name)
    Path(path).write_text(html, encoding="utf-8")
    return path



_TEMPLATE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>QA Report — {{ start_url }}</title>
<style>
  :root { --crit:#d7263d; --high:#f46036; --med:#f0a202; --low:#8899a6;
          --ok:#2a9d8f; --ink:#1d2733; --muted:#64748b; --line:#e5e9f0; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
         color: var(--ink); background:#f7f9fc; line-height:1.5; }
  header { background:#1d2733; color:#fff; padding:28px 32px; }
  header h1 { margin:0 0 4px; font-size:20px; }
  header .sub { color:#aebacb; font-size:13px; word-break:break-all; }
  .wrap { max-width: 960px; margin: 0 auto; padding: 24px 32px 64px; }
  .cards { display:flex; flex-wrap:wrap; gap:12px; margin:20px 0; }
  .card { background:#fff; border:1px solid var(--line); border-radius:10px;
          padding:14px 18px; flex:1; min-width:120px; }
  .card .n { font-size:26px; font-weight:700; }
  .card .l { font-size:12px; color:var(--muted); text-transform:uppercase;
             letter-spacing:.04em; }
  .verdict { display:flex; align-items:center; gap:16px; background:#fff;
             border:1px solid var(--line); border-radius:12px; padding:18px 22px; }
  .score { font-size:34px; font-weight:800; }
  .pill { display:inline-block; padding:2px 10px; border-radius:999px;
          font-size:11px; font-weight:700; color:#fff; text-transform:uppercase; }
  .crit{background:var(--crit)} .high{background:var(--high)}
  .medium{background:var(--med)} .low{background:var(--low)} .info{background:#64748b}
  h2 { margin:32px 0 8px; font-size:16px; }
  .issue { background:#fff; border:1px solid var(--line); border-left:5px solid #ccc;
           border-radius:10px; padding:16px 18px; margin:12px 0; }
  .issue.crit{border-left-color:var(--crit)} .issue.high{border-left-color:var(--high)}
  .issue.medium{border-left-color:var(--med)} .issue.low{border-left-color:var(--low)}
  .issue h3 { margin:0 0 6px; font-size:15px; display:flex; gap:10px; align-items:center;}
  .meta { font-size:12px; color:var(--muted); margin:4px 0; word-break:break-all; }
  .block { margin-top:8px; font-size:14px; }
  .block b { color:var(--ink); }
  .fix { background:#f1f8f5; border:1px solid #cdeee5; border-radius:8px;
         padding:8px 12px; margin-top:8px; font-size:14px; }
  .shot { margin-top:10px; }
  .shot img { max-width:100%; border:1px solid var(--line); border-radius:8px; }
  .page { background:#fff; border:1px solid var(--line); border-radius:10px;
          padding:16px 18px; margin:12px 0; }
  .thumbs { display:flex; gap:10px; flex-wrap:wrap; margin-top:10px; }
  .thumb { flex:1; min-width:180px; }
  .thumb .cap { font-size:11px; color:var(--muted); margin-bottom:4px; }
  .thumb img { width:100%; border:1px solid var(--line); border-radius:6px; }
  code { background:#eef2f7; padding:1px 5px; border-radius:4px; font-size:12px; }
  .foot { color:var(--muted); font-size:12px; margin-top:28px; text-align:center;}
</style>
</head>
<body>
<header>
  <h1>AI Visual Website QA Report</h1>
  <div class="sub">{{ start_url }} &nbsp;•&nbsp; {{ generated }} &nbsp;•&nbsp;
       AI: {{ ai_provider }}</div>
</header>
<div class="wrap">

  <div class="verdict">
    <div class="score">{{ score }}<span style="font-size:14px;color:#64748b">/100</span></div>
    <div>
      <div style="font-weight:700;font-size:18px">{{ verdict }}</div>
      <div class="meta">{{ by_sev['Critical'] }} critical ·
        {{ by_sev['High'] }} high · {{ by_sev['Medium'] }} medium ·
        {{ by_sev['Low'] }} low</div>
    </div>
  </div>

  <div class="cards">
    <div class="card"><div class="n">{{ total }}</div><div class="l">Checks</div></div>
    <div class="card"><div class="n" style="color:var(--ok)">{{ passed }}</div><div class="l">Passed</div></div>
    <div class="card"><div class="n" style="color:var(--crit)">{{ failed }}</div><div class="l">Failed</div></div>
    <div class="card"><div class="n" style="color:var(--med)">{{ warned }}</div><div class="l">Warnings</div></div>
    <div class="card"><div class="n">{{ pages|length }}</div><div class="l">Pages</div></div>
  </div>

  <h2>Issues found ({{ issues|length }})</h2>
  {% for i in issues %}
  <div class="issue {{ i.sev_class }}">
    <h3><span class="pill {{ i.sev_class }}">{{ i.severity }}</span> {{ i.title }}
        <span class="meta" style="margin-left:auto">{{ i.category }}</span></h3>
    <div class="meta">on {{ i.page_url }}{% if i.selector %} · element <code>{{ i.selector }}</code>{% endif %}
         {% if i.source == 'ai' %} · AI-assessed{% endif %}</div>
    {% if i.description %}<div class="block">{{ i.description }}</div>{% endif %}
    {% if i.explanation %}<div class="block"><b>Why it matters:</b> {{ i.explanation }}</div>{% endif %}
    {% if i.fix %}<div class="fix"><b>Suggested fix:</b> {{ i.fix }}</div>{% endif %}
    {% if i.shot %}<div class="shot"><img src="{{ i.shot }}" alt="evidence"></div>{% endif %}
  </div>
  {% else %}
  <p>No issues found. 🎉</p>
  {% endfor %}

  <h2>Pages tested ({{ pages|length }})</h2>
  {% for p in pages %}
  <div class="page">
    <div style="font-weight:700">{{ p.title or '(no title)' }}</div>
    <div class="meta">{{ p.url }}</div>
    {% if p.loaded_ok %}
      <div class="meta">{{ p.inventory.links }} links ·
        {{ p.inventory.buttons }} buttons · {{ p.inventory.forms }} forms ·
        {{ p.inventory.images }} images &nbsp;|&nbsp;
        {{ p.total }} checks, {{ p.failed }} failed, {{ p.warned }} warnings,
        {{ p.issues }} issues</div>
      {% if p.shots %}
      <div class="thumbs">
        {% for name, src in p.shots.items() %}
        <div class="thumb"><div class="cap">{{ name }}</div><img src="{{ src }}"></div>
        {% endfor %}
      </div>
      {% endif %}
      {% if p.trace %}
      <details style="margin-top:12px">
        <summary style="cursor:pointer;font-size:13px;font-weight:600;color:var(--ink)">Agent Trace ({{ p.trace|length }} steps)</summary>
        <table style="width:100%;border-collapse:collapse;margin-top:8px;font-size:12px">
          <thead>
            <tr style="text-align:left;border-bottom:1px solid var(--line);color:var(--muted)">
              <th style="padding:4px 6px">#</th>
              <th style="padding:4px 6px">Tool</th>
              <th style="padding:4px 6px">Reason</th>
              <th style="padding:4px 6px">Result</th>
            </tr>
          </thead>
          <tbody>
            {% for t in p.trace %}
            <tr style="border-bottom:1px solid var(--line)">
              <td style="padding:4px 6px">{{ t.step }}</td>
              <td style="padding:4px 6px"><code>{{ t.tool }}</code></td>
              <td style="padding:4px 6px">{{ t.reason }}</td>
              <td style="padding:4px 6px">{{ t.summary }}</td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </details>
      {% endif %}
    {% else %}
      <div class="meta" style="color:var(--crit)">Failed to load: {{ p.load_error }}</div>
    {% endif %}
  </div>
  {% endfor %}

  <div class="foot">Generated by AI Visual Website QA Agent</div>
</div>
</body>
</html>
"""