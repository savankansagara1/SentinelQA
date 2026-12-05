import React from "react";
import { History, Plus } from "lucide-react";
import Logo from "./Logo.jsx";

export default function Navbar({ health, activeView, historyCount, onNavigate }) {
  const isOnline = health?.status === "online";

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <button className="brand" onClick={() => onNavigate("start")} type="button">
          <Logo />
        </button>

        <div className="top-right">
          <div
            className={`health-pill ${isOnline ? "online" : "down"}`}
            title={`Model: ${health?.model || "gemini-2.0-flash"}`}
          >
            <span className="health-dot" aria-hidden="true" />
            <span>
              {health
                ? isOnline
                  ? `AI Online · ${health.keys_configured} key${health.keys_configured === 1 ? "" : "s"}`
                  : "AI Service Down"
                : "Checking AI…"}
            </span>
          </div>

          <nav className="top-actions" aria-label="Primary navigation">
            <button
              className={`nav-tab ${activeView === "start" ? "active" : ""}`}
              onClick={() => onNavigate("start")}
              type="button"
            >
              <Plus size={15} /> New Scan
            </button>
            <button
              className={`nav-tab ${activeView === "history" ? "active" : ""}`}
              onClick={() => onNavigate("history")}
              type="button"
            >
              <History size={15} /> History <span className="badge-count">{historyCount}</span>
            </button>
          </nav>
        </div>
      </div>
    </header>
  );
}
