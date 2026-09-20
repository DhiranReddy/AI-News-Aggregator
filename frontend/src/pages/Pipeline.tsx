import { useEffect, useState } from "react";
import { api } from "../api";
import { plural } from "../format";
import type { PipelineRun, PipelineStatus } from "../types";

const STATUS_LABELS: Record<string, { label: string; className: string }> = {
  running: { label: "Scanning", className: "run-state running" },
  success: { label: "Completed", className: "run-state success" },
  failed: { label: "Failed", className: "run-state failed" },
  idle: { label: "Idle", className: "run-state" },
};

export default function Pipeline() {
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [runs, setRuns] = useState<PipelineRun[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedRun, setExpandedRun] = useState<string | null>(null);

  async function load() {
    try {
      const [nextStatus, nextRuns] = await Promise.all([
        api.pipelineStatus(),
        api.pipelineRuns(),
      ]);
      setStatus(nextStatus);
      setRuns(nextRuns);
    } catch (e) {
      setError(String(e));
    }
  }

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  async function run() {
    setRunning(true);
    setError(null);
    try {
      await api.runPipeline();
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning(false);
    }
  }

  const runStatus = STATUS_LABELS[status?.status || "idle"] || STATUS_LABELS.idle;
  const recentRun = runs[0];
  // Counts the run actually recorded. (The old "scan confidence" here was
  // 50 + digests * 8 - failures * 6, a number with no meaning behind it.)
  const engineSummary = [
    {
      label: "Articles processed",
      value: String(recentRun?.fetched_articles || 0),
      detail: recentRun ? "Items captured in the latest scan" : "Awaiting first run",
    },
    {
      label: "AI summaries",
      value: String(recentRun ? recentRun.summarized_articles - recentRun.fallback_summaries : 0),
      detail: !recentRun?.summarized_articles
        ? "no summaries recorded for this run"
        : recentRun.fallback_summaries
          ? `${recentRun.fallback_summaries} fell back to plain text`
          : "every summary came from the model",
    },
    {
      label: "Digest yield",
      value: String(recentRun?.digests_created || 0),
      detail: recentRun ? "Briefs generated from the latest fetch" : "No digests generated yet",
    },
  ];

  return (
    <div>
      <div className="page-head">
        <h2>Digest Engine</h2>
        <button
          className="scan-button"
          onClick={run}
          disabled={running || status?.status === "running"}
        >
          {running || status?.status === "running" ? "Scanning…" : "↻ Scan now"}
        </button>
      </div>

      {error && <p className="muted">{error}</p>}

      {/* Status card */}
      <div className="engine-status-bar" style={{ marginBottom: 28 }}>
        <div className="engine-stat">
          <span className={`engine-dot ${status?.status || "idle"}`} />
          <div>
            <div className="engine-stat-value">{runStatus.label}</div>
            <div className="engine-stat-label">Engine status</div>
          </div>
        </div>
        <div className="engine-stat">
          <div>
            <div className="engine-stat-value">
              {status?.last_run
                ? new Date(status.last_run).toLocaleString()
                : "No scan yet"}
            </div>
            <div className="engine-stat-label">Last scan</div>
          </div>
        </div>
        <div className="engine-stat">
          <div>
            <div className="engine-stat-value">
              {runs.reduce((sum, r) => sum + r.fetched_articles, 0)}
            </div>
            <div className="engine-stat-label">Articles fetched (all time)</div>
          </div>
        </div>
        <div className="engine-stat">
          <div>
            <div className="engine-stat-value">
              {runs.reduce((sum, r) => sum + r.digests_created, 0)}
            </div>
            <div className="engine-stat-label">Digests created (all time)</div>
          </div>
        </div>
      </div>

      {status?.message && (
        <div className="notice" role="status">
          {status.message}
        </div>
      )}

      <section
        className="card"
        style={{
          marginBottom: 28,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(237,232,224,0.96))",
          borderColor: "rgba(23,37,52,0.35)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Latest scan
            </div>
            <h3 style={{ margin: "6px 0 0" }}>What the last run produced</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            A quick look at the health of the current scan pipeline.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {engineSummary.map((item) => (
            <div key={item.label} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.label}</div>
              <div style={{ fontSize: 24, fontWeight: 800, marginTop: 10, color: "var(--ink)" }}>{item.value}</div>
              <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Run history */}
      <div className="pipeline-history">
        <div className="page-head">
          <h2>Scan history</h2>
        </div>

        {runs.length === 0 ? (
          <div className="empty">No scans recorded yet. Click "Scan now" to begin.</div>
        ) : (
          <div className="run-list">
            {runs.map((run) => {
              const st = STATUS_LABELS[run.status] || STATUS_LABELS.idle;
              const isExpanded = expandedRun === run.id;
              return (
                <div key={run.id}>
                  <div
                    className="run-row"
                    onClick={() => setExpandedRun(isExpanded ? null : run.id)}
                    style={{ cursor: "pointer" }}
                  >
                    <span className={st.className}>{st.label}</span>
                    <div>
                      <b>{run.message || "Pipeline scan"}</b>
                      <small>
                        Started{" "}
                        {run.started_at
                          ? new Date(run.started_at).toLocaleString()
                          : "—"}
                      </small>
                    </div>
                    <time>
                      {run.fetched_articles > 0
                        ? `${plural(run.fetched_articles, "article", "articles")} · ${plural(run.digests_created, "digest", "digests")}`
                        : run.status === "running"
                        ? "In progress"
                        : "No articles"}
                    </time>
                  </div>

                  {isExpanded && (
                    <div className="run-detail">
                      <div className="run-detail-grid">
                        <div className="run-detail-stat">
                          <b>{run.fetched_articles}</b>
                          <span>Articles fetched</span>
                        </div>
                        <div className="run-detail-stat">
                          <b>{run.summarized_articles}</b>
                          <span>Summarized</span>
                        </div>
                        <div className="run-detail-stat">
                          <b>{run.summarizer_failures}</b>
                          <span>Summarizer failures</span>
                        </div>
                        <div className={`run-detail-stat${run.fallback_summaries > 0 ? " warn" : ""}`}>
                          <b>{run.fallback_summaries}</b>
                          <span>Fell back to non-AI text</span>
                        </div>
                        <div className="run-detail-stat">
                          <b>{run.digests_created}</b>
                          <span>Digests created</span>
                        </div>
                      </div>

                      {run.source_results && run.source_results.length > 0 && (
                        <div className="run-detail-section">
                          <h4>Per-source results</h4>
                          <table className="run-detail-table">
                            <thead>
                              <tr>
                                <th>Source</th>
                                <th>Articles</th>
                                <th>Error</th>
                              </tr>
                            </thead>
                            <tbody>
                              {run.source_results.map((sr, i) => (
                                <tr key={i}>
                                  <td>
                                    <strong>{sr.source_name}</strong>
                                  </td>
                                  <td>{sr.item_count}</td>
                                  <td>
                                    {sr.error ? (
                                      <span className="error-text">
                                        {sr.error}
                                      </span>
                                    ) : (
                                      <span className="ok-text">OK</span>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}

                      {run.skipped && run.skipped.length > 0 && (
                        <div className="run-detail-section">
                          <h4>
                            Skipped articles ({run.skipped.length})
                          </h4>
                          <div className="skipped-list">
                            {run.skipped.slice(0, 20).map((sk, i) => (
                              <div className="skipped-item" key={i}>
                                <span className="skipped-title">
                                  {sk.title}
                                </span>
                                <span className="skipped-reason">
                                  {sk.reason}
                                </span>
                                <span className="skipped-source">
                                  {sk.source}
                                </span>
                              </div>
                            ))}
                            {run.skipped.length > 20 && (
                              <div className="skipped-more">
                                …and {run.skipped.length - 20} more
                              </div>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}