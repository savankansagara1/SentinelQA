import React from "react";
import { RefreshCw } from "lucide-react";

export default function HistoryView({ history, onRefresh, onOpenScan }) {
  return (
    <section className="panel" aria-labelledby="history-heading">
      <div className="panel-head">
        <h1 id="history-heading">Scan History</h1>
        <button type="button" className="btn-ghost-dark" onClick={onRefresh}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>
      {history.length === 0 ? (
        <p className="empty-state">No scans yet. Start a scan from the home screen.</p>
      ) : (
        <div className="history-list">
          {history.map((item) => (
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
              <span className="score-chip">
                {item.score !== null ? `${item.score}/100` : item.status}
              </span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
