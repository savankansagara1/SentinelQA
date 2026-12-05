import React, { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Download, FileText } from "lucide-react";

function HealthGauge({ score }) {
  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (Math.max(0, Math.min(100, score)) / 100) * circumference;
  const strokeColor = score < 50 ? "var(--crit)" : score < 80 ? "var(--med)" : "var(--ok)";

  return (
    <div className="gauge-wrap">
      <svg width="92" height="92" viewBox="0 0 92 92" className="gauge-svg">
        <circle cx="46" cy="46" r={radius} fill="none" stroke="#e2e8f0" strokeWidth="8" />
        <circle
          cx="46"
          cy="46"
          r={radius}
          fill="none"
          stroke={strokeColor}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={{ transition: "stroke-dashoffset 0.6s ease" }}
        />
      </svg>
      <div className="gauge-center">
        <span className="score-num tabular">{score}</span>
        <span className="score-den">/100</span>
      </div>
    </div>
  );
}

function IssueCard({ issue, onZoom }) {
  const [open, setOpen] = useState(false);
  const sevClass = (issue.severity || "medium").toLowerCase();
  const ev = issue.evidence || {};
  const conf = Math.round((issue.confidence ?? 1) * 100);
  const srcBadge = issue.source === "ai_vision" ? "Gemini Vision" : "Gemini Agent";

  return (
    <div className={`issue-card ${sevClass}`}>
      <button
        type="button"
        className="issue-head-btn"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        <span className={`sev-pill ${sevClass}`}>{issue.severity}</span>
        <span className="issue-title">{issue.title}</span>
        <span className="issue-tags">
          <span>{issue.category}</span>
          <span>· {srcBadge} ({conf}%)</span>
        </span>
      </button>

      {open && (
        <div className="issue-body">
          <div className="muted-small">
            Page: {issue.page_url}
            {ev.selector && (
              <> · Element: <code>{ev.selector}</code></>
            )}
          </div>
          {issue.description && <p>{issue.description}</p>}
          {issue.explanation && (
            <p>
              <strong>Why it matters:</strong> {issue.explanation}
            </p>
          )}
          {issue.suggested_fix && (
            <div className="issue-fix">
              <strong>Suggested fix:</strong> {issue.suggested_fix}
            </div>
          )}
          {ev.screenshot_url && (
            <div className="issue-shot">
              <img
                src={ev.screenshot_url}
                alt="Evidence screenshot"
                onClick={() => onZoom(ev.screenshot_url)}
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ResultsDashboard({ data, onZoom }) {
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  const s = data.summary || {};
  const score = s.health_score ?? 0;
  const bySev = s.issues_by_severity || {};
  const maxSev = Math.max(1, ...["Critical", "High", "Medium", "Low"].map((k) => bySev[k] || 0));
  const sevColors = {
    Critical: "var(--crit)",
    High: "var(--high)",
    Medium: "var(--med)",
    Low: "var(--low)",
  };

  const categoryCounts = useMemo(() => {
    const counts = {};
    for (const issue of data.issues || []) {
      const cat = issue.category || "Other";
      counts[cat] = (counts[cat] || 0) + 1;
    }
    return Object.entries(counts).sort((a, b) => b[1] - a[1]);
  }, [data.issues]);
  const maxCat = Math.max(1, ...categoryCounts.map(([, c]) => c));

  const filteredIssues = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return (data.issues || []).filter((i) => {
      const matchSev = severityFilter === "ALL" || i.severity === severityFilter;
      const matchCat = categoryFilter === "ALL" || i.category === categoryFilter;
      const matchQ =
        !q ||
        (i.title || "").toLowerCase().includes(q) ||
        (i.description || "").toLowerCase().includes(q) ||
        (i.explanation || "").toLowerCase().includes(q);
      return matchSev && matchCat && matchQ;
    });
  }, [data.issues, severityFilter, categoryFilter, searchQuery]);

  return (
    <section aria-labelledby="res-verdict">
      <div className="results-banner">
        <HealthGauge score={score} />
        <div className="banner-meta">
          <div className="banner-badges">
            <span className="mode-badge">Gemini AI ({data.ai_provider || "gemini-2.0-flash"})</span>
            {data.finished_at && (
              <span className="muted-small">{new Date(data.finished_at).toLocaleString()}</span>
            )}
          </div>
          <h1 id="res-verdict">{s.verdict || "QA Report"}</h1>
          <div className="banner-url">{data.start_url}</div>
        </div>
        <div className="banner-actions">
          <a className="btn-primary" href={`/api/scans/${data.scan_id}/report.pdf`} download>
            <FileText size={15} /> Download PDF
          </a>
          <a className="btn-secondary" href={`/api/scans/${data.scan_id}/report.html`} download>
            <Download size={15} /> Export HTML
          </a>
          <a className="btn-ghost-dark" href={`/api/scans/${data.scan_id}/report.json`} download>
            <Download size={15} /> Export JSON
          </a>
        </div>
      </div>

      <div className="summary-cards">
        <div className="sum-card"><div className="n tabular">{s.total_checks ?? 0}</div><div className="l">Total Checks</div></div>
        <div className="sum-card"><div className="n tabular" style={{ color: "var(--ok)" }}>{s.passed ?? 0}</div><div className="l">Passed</div></div>
        <div className="sum-card"><div className="n tabular" style={{ color: "var(--crit)" }}>{s.failed ?? 0}</div><div className="l">Failed</div></div>
        <div className="sum-card"><div className="n tabular" style={{ color: "var(--med)" }}>{s.warnings ?? 0}</div><div className="l">Warnings</div></div>
        <div className="sum-card"><div className="n tabular">{s.pages ?? 0}</div><div className="l">Pages Tested</div></div>
      </div>

      <div className="analytics-grid">
        <div className="panel" style={{ marginBottom: 0 }}>
          <div className="panel-head">
            <h2>Severity Distribution</h2>
          </div>
          <div className="sev-bars">
            {["Critical", "High", "Medium", "Low"].map((sev) => {
              const cnt = bySev[sev] || 0;
              const pct = Math.round((cnt / maxSev) * 100);
              return (
                <div key={sev} className="sev-row">
                  <span>{sev}</span>
                  <div className="sev-track">
                    <div className="sev-fill" style={{ width: `${pct}%`, background: sevColors[sev] }} />
                  </div>
                  <span className="tabular">{cnt}</span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="panel" style={{ marginBottom: 0 }}>
          <div className="panel-head">
            <h2>Issues by Category</h2>
          </div>
          {categoryCounts.length === 0 ? (
            <p className="empty-state">No issues categorized.</p>
          ) : (
            <div className="sev-bars">
              {categoryCounts.map(([cat, cnt]) => {
                const pct = Math.round((cnt / maxCat) * 100);
                return (
                  <div key={cat} className="sev-row">
                    <span>{cat}</span>
                    <div className="sev-track">
                      <div className="sev-fill" style={{ width: `${pct}%`, background: "var(--primary)" }} />
                    </div>
                    <span className="tabular">{cnt}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <section className="panel" aria-labelledby="issues-heading">
        <div className="panel-head">
          <h2 id="issues-heading">Detected Issues ({filteredIssues.length})</h2>
          <div className="filters">
            <input
              type="search"
              placeholder="Search issues…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search issues"
            />
            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              aria-label="Filter by severity"
            >
              <option value="ALL">All Severities</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label="Filter by category"
            >
              <option value="ALL">All Categories</option>
              <option value="Functional">Functional</option>
              <option value="Visual">Visual</option>
              <option value="Responsive">Responsive</option>
              <option value="Accessibility">Accessibility</option>
              <option value="Structure">Structure</option>
              <option value="Content">Content</option>
            </select>
          </div>
        </div>
        {filteredIssues.length === 0 ? (
          <p className="empty-state">No issues match the current filter.</p>
        ) : (
          <div className="issues-list">
            {filteredIssues.map((issue) => (
              <IssueCard key={issue.id} issue={issue} onZoom={onZoom} />
            ))}
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="pages-heading">
        <div className="panel-head">
          <h2 id="pages-heading">Inspected Pages &amp; Agent Traces</h2>
        </div>
        <div className="pages-list">
          {(data.pages || []).map((p, idx) => (
            <div key={idx} className="page-card">
              <strong>{p.title || "(no title)"}</strong>
              <div className="muted-small">{p.url}</div>
              <div className="muted-small" style={{ marginTop: 4 }}>
                {p.checks?.length || 0} checks · {p.issues?.length || 0} issues
              </div>

              {p.screenshot_urls && Object.keys(p.screenshot_urls).length > 0 && (
                <div className="page-gallery">
                  {Object.entries(p.screenshot_urls).map(([vp, url]) => (
                    <div key={vp} className="shot-card" onClick={() => onZoom(url)}>
                      <img src={url} alt={`${vp} screenshot`} />
                      <div className="shot-cap">{vp}</div>
                    </div>
                  ))}
                </div>
              )}

              {p.trace && p.trace.length > 0 && (
                <details style={{ marginTop: 12 }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13 }}>
                    Agent Trace ({p.trace.length} steps)
                  </summary>
                  <table className="page-trace-table">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Tool</th>
                        <th>Reason</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody>
                      {p.trace.map((t, ti) => (
                        <tr key={ti}>
                          <td>{t.step}</td>
                          <td><code>{t.tool}</code></td>
                          <td>{t.reason}</td>
                          <td>{t.result_summary}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              )}
            </div>
          ))}
        </div>
      </section>
    </section>
  );
}
