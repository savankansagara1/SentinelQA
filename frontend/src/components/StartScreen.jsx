import React, { useState } from "react";
import { Eye, FileText, Globe, Monitor, Play, ShieldCheck, Smartphone, Sparkles, Tablet } from "lucide-react";

export default function StartScreen({ history, onStartScan, onOpenScan }) {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(3);
  const [viewports, setViewports] = useState(["desktop", "tablet", "mobile"]);
  const [error, setError] = useState("");

  function toggleViewport(vp) {
    setViewports((prev) =>
      prev.includes(vp) ? prev.filter((item) => item !== vp) : [...prev, vp]
    );
  }

  function handleSubmit(e) {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Please enter a valid URL (e.g. https://example.com).");
      return;
    }
    setError("");
    onStartScan({
      url: trimmed,
      max_pages: Number(maxPages) || 3,
      viewports: viewports.length ? viewports : ["desktop", "tablet", "mobile"],
    });
  }

  function handleDemo() {
    setError("");
    onStartScan({
      url: "demo",
      max_pages: Number(maxPages) || 3,
      viewports: viewports.length ? viewports : ["desktop", "tablet", "mobile"],
    });
  }

  const vpOptions = [
    { id: "desktop", label: "Desktop", Icon: Monitor },
    { id: "tablet", label: "Tablet", Icon: Tablet },
    { id: "mobile", label: "Mobile", Icon: Smartphone },
  ];

  return (
    <section aria-labelledby="start-heading">
      <div className="hero-panel">
        <div className="eyebrow">
          <Sparkles size={13} /> Gemini Multimodal · Observe → Think → Act
        </div>
        <h1 id="start-heading">Autonomous AI Visual &amp; Functional Website QA</h1>
        <p className="subtitle">
          Deploy an autonomous QA engineer on any web application. It crawls same-domain
          routes, probes interactive controls, inspects multi-viewport screenshots with
          Gemini Vision, and exports executive PDF, HTML, and JSON reports.
        </p>

        <form onSubmit={handleSubmit} noValidate>
          <div className="command-bar">
            <div className="url-input-wrap">
              <Globe size={18} color="#64748b" aria-hidden="true" />
              <label htmlFor="url-input" className="sr-only">Website URL</label>
              <input
                id="url-input"
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://your-website.com"
                autoComplete="url"
                required
              />
            </div>
            <button type="submit" className="btn-primary">
              <Play size={15} /> Run AI QA
            </button>
            <button type="button" className="btn-secondary" onClick={handleDemo}>
              Launch Demo
            </button>
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}

          <div className="options-grid">
            <div className="opt-card">
              <div className="opt-head">
                <label htmlFor="max-pages" className="opt-label">Crawl Depth Limit</label>
                <span className="opt-badge tabular">{maxPages} {maxPages === 1 ? "page" : "pages"}</span>
              </div>
              <input
                id="max-pages"
                type="range"
                min="1"
                max="10"
                value={maxPages}
                onChange={(e) => setMaxPages(Number(e.target.value))}
              />
            </div>

            <fieldset className="opt-card vp-fieldset">
              <div className="opt-head">
                <legend className="opt-label">Target Viewports</legend>
                <span className="muted-small">{viewports.length} selected</span>
              </div>
              <div className="vp-pills">
                {vpOptions.map(({ id, label, Icon }) => {
                  const selected = viewports.includes(id);
                  return (
                    <button
                      key={id}
                      type="button"
                      className={`vp-pill ${selected ? "selected" : ""}`}
                      onClick={() => toggleViewport(id)}
                      aria-pressed={selected}
                    >
                      <Icon size={14} /> {label}
                    </button>
                  );
                })}
              </div>
            </fieldset>
          </div>
        </form>
      </div>

      <div className="cap-grid">
        <div className="cap-card">
          <div className="cap-icon"><Eye size={17} /></div>
          <h3>Gemini Vision Perception</h3>
          <p>Detects overlaps, broken layouts, clipped text, and contrast defects directly from screenshots.</p>
        </div>
        <div className="cap-card">
          <div className="cap-icon"><ShieldCheck size={17} /></div>
          <h3>Safe Functional Probing</h3>
          <p>Tests links, broken images, forms, and interactive buttons while skipping destructive actions.</p>
        </div>
        <div className="cap-card">
          <div className="cap-icon"><FileText size={17} /></div>
          <h3>Executive PDF &amp; JSON</h3>
          <p>Generates client-ready A4 PDF reports with severity scoring, AI fixes, and screenshot evidence.</p>
        </div>
      </div>

      <section className="history-preview" aria-labelledby="recent-heading">
        <div className="section-head">
          <h2 id="recent-heading">Recent QA Runs</h2>
        </div>
        {history.length === 0 ? (
          <p className="empty-state">No scans yet. Enter a URL above or click <strong>Launch Demo</strong>.</p>
        ) : (
          <div className="history-list">
            {history.slice(0, 5).map((item) => (
              <button
                key={item.id}
                type="button"
                className="history-item"
                onClick={() => onOpenScan(item.id)}
              >
                <div>
                  <div className="history-url">{item.url}</div>
                  <div className="history-meta">
                    {new Date(item.started_at).toLocaleString()} · {item.verdict} · {item.ai_provider}
                  </div>
                </div>
                <span className="score-chip tabular">
                  {item.score !== null ? `${item.score}/100` : item.status}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>
    </section>
  );
}
