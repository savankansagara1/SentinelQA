import React from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

export default function LiveRunScreen({
  targetUrl,
  statusText,
  progress,
  traces,
  screenshots,
  errorState,
  onRetry,
  onBackHome,
  onZoom,
}) {
  return (
    <section aria-labelledby="live-heading">
      <div className="live-header">
        <div>
          <div className="live-pill">
            <span className="pulse" aria-hidden="true" /> AI Agent Active
          </div>
          <h1 id="live-heading" className="live-url">
            {targetUrl === "demo" ? "Bundled Demo Site" : targetUrl}
          </h1>
        </div>
        <div className="live-status">{statusText}</div>
      </div>

      <div
        className="progress-track"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
      >
        <div className="progress-fill" style={{ width: `${progress}%` }} />
      </div>

      {errorState && (
        <div className="service-down-card" role="alert">
          <div className="service-down-icon" aria-hidden="true">
            <AlertTriangle size={20} />
          </div>
          <div className="service-down-body">
            <h2>{errorState.title}</h2>
            <p>{errorState.message}</p>
            <div className="service-down-actions">
              <button type="button" className="btn-primary" onClick={onRetry}>
                <RotateCcw size={15} /> Try Again
              </button>
              <button type="button" className="btn-ghost-dark" onClick={onBackHome}>
                Back to Start
              </button>
            </div>
          </div>
        </div>
      )}

      {!errorState && (
        <div className="live-grid">
          <div className="panel">
            <div className="panel-head">
              <h2>Live Agent Reasoning Trace</h2>
              <span className="muted-small">{traces.length} steps</span>
            </div>
            <div className="trace-feed" aria-live="polite">
              {traces.length === 0 ? (
                <p className="empty-state">Waiting for agent steps…</p>
              ) : (
                traces.map((t, idx) => (
                  <div key={idx} className={`trace-item ${t.status || "ok"}`}>
                    <div className="trace-top">
                      <span className="trace-tool mono">
                        #{t.step ?? idx + 1} {t.tool}
                      </span>
                      <span className="muted-small">{t.status || "ok"}</span>
                    </div>
                    {t.reason && <div className="trace-reason">{t.reason}</div>}
                    <div className="trace-summary">{t.result_summary}</div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="panel">
            <div className="panel-head">
              <h2>Captured Viewport Evidence</h2>
              <span className="muted-small">{screenshots.length} captured</span>
            </div>
            {screenshots.length === 0 ? (
              <p className="empty-state">Waiting for first screenshot…</p>
            ) : (
              <div className="live-shots-grid">
                {screenshots.map((s, idx) => (
                  <div key={idx} className="shot-card" onClick={() => onZoom(s.url_path)}>
                    <img src={s.url_path} alt={`${s.viewport} screenshot`} />
                    <div className="shot-cap">{s.viewport}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
