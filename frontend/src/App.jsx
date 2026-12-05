import React, { useCallback, useEffect, useRef, useState } from "react";
import Navbar from "./components/Navbar.jsx";
import StartScreen from "./components/StartScreen.jsx";
import LiveRunScreen from "./components/LiveRunScreen.jsx";
import ResultsDashboard from "./components/ResultsDashboard.jsx";
import HistoryView from "./components/HistoryView.jsx";
import Lightbox from "./components/Lightbox.jsx";

export default function App() {
  const [view, setView] = useState("start");
  const [health, setHealth] = useState(null);
  const [history, setHistory] = useState([]);
  const [lightboxSrc, setLightboxSrc] = useState(null);

  // Live run state
  const [lastPayload, setLastPayload] = useState(null);
  const [liveTargetUrl, setLiveTargetUrl] = useState("");
  const [liveStatus, setLiveStatus] = useState("Initializing…");
  const [liveProgress, setLiveProgress] = useState(10);
  const [liveTraces, setLiveTraces] = useState([]);
  const [liveShots, setLiveShots] = useState([]);
  const [liveError, setLiveError] = useState(null);

  // Results state
  const [resultsData, setResultsData] = useState(null);
  const eventSourceRef = useRef(null);

  const fetchHealth = useCallback(async () => {
    try {
      const resp = await fetch("/api/health");
      setHealth(await resp.json());
    } catch {
      setHealth({ status: "unavailable", keys_configured: 0 });
    }
  }, []);

  const fetchHistory = useCallback(async () => {
    try {
      const resp = await fetch("/api/scans");
      if (resp.ok) setHistory(await resp.json());
    } catch {
      // ignore transient network errors
    }
  }, []);

  useEffect(() => {
    fetchHealth();
    fetchHistory();
    return () => {
      if (eventSourceRef.current) eventSourceRef.current.close();
    };
  }, [fetchHealth, fetchHistory]);

  const openScanResults = useCallback(async (scanId) => {
    const resp = await fetch(`/api/scans/${scanId}`);
    if (!resp.ok) return;
    const data = await resp.json();
    setResultsData(data);
    setView("results");
  }, []);

  const startScan = useCallback(
    async (payload) => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }

      setLastPayload(payload);
      setLiveTargetUrl(payload.url);
      setLiveStatus("Launching AI agent…");
      setLiveProgress(10);
      setLiveTraces([]);
      setLiveShots([]);
      setLiveError(null);
      setView("live");

      try {
        const resp = await fetch("/api/scans", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          setLiveProgress(100);
          setLiveStatus("Service unavailable");
          setLiveError({
            title: resp.status === 503 ? "AI Service Unavailable" : "Unable to Start Scan",
            message: err.detail || "The AI service is currently down. Please check again later.",
          });
          return;
        }
        const job = await resp.json();
        setLiveTargetUrl(job.url);

        let steps = 0;
        const es = new EventSource(`/api/scans/${job.scan_id}/stream`);
        eventSourceRef.current = es;

        es.onmessage = async (msg) => {
          const evt = JSON.parse(msg.data);
          if (evt.type === "status" || evt.type === "page" || evt.type === "tool") {
            setLiveStatus(evt.message);
            setLiveProgress(Math.min(85, 15 + steps * 5));
          } else if (evt.type === "trace") {
            steps += 1;
            setLiveProgress(Math.min(92, 15 + steps * 4));
            setLiveTraces((prev) => [...prev, evt.data || { result_summary: evt.message }]);
          } else if (evt.type === "screenshot" && evt.data?.url_path) {
            setLiveShots((prev) => [...prev, evt.data]);
          } else if (evt.type === "done") {
            setLiveProgress(100);
            setLiveStatus("Complete! Loading dashboard…");
            es.close();
            eventSourceRef.current = null;
            await openScanResults(job.scan_id);
            fetchHistory();
          } else if (evt.type === "error") {
            es.close();
            eventSourceRef.current = null;
            setLiveProgress(100);
            setLiveStatus("Service unavailable");
            setLiveError({
              title: "AI Service Down",
              message: evt.message || "AI service is currently down. Please check again later.",
            });
            fetchHealth();
          }
        };
      } catch {
        setLiveProgress(100);
        setLiveStatus("Connection error");
        setLiveError({
          title: "Connection Error",
          message: "Could not reach the backend server. Please check again later.",
        });
      }
    },
    [fetchHealth, fetchHistory, openScanResults]
  );

  return (
    <>
      <Navbar
        health={health}
        activeView={view}
        historyCount={history.length}
        onNavigate={(target) => {
          setView(target);
          fetchHealth();
          fetchHistory();
        }}
      />

      <main className="container">
        {view === "start" && (
          <StartScreen
            history={history}
            onStartScan={startScan}
            onOpenScan={openScanResults}
          />
        )}

        {view === "live" && (
          <LiveRunScreen
            targetUrl={liveTargetUrl}
            statusText={liveStatus}
            progress={liveProgress}
            traces={liveTraces}
            screenshots={liveShots}
            errorState={liveError}
            onRetry={() => lastPayload && startScan(lastPayload)}
            onBackHome={() => setView("start")}
            onZoom={setLightboxSrc}
          />
        )}

        {view === "results" && resultsData && (
          <ResultsDashboard data={resultsData} onZoom={setLightboxSrc} />
        )}

        {view === "history" && (
          <HistoryView
            history={history}
            onRefresh={fetchHistory}
            onOpenScan={openScanResults}
          />
        )}
      </main>

      <Lightbox src={lightboxSrc} onClose={() => setLightboxSrc(null)} />
    </>
  );
}
