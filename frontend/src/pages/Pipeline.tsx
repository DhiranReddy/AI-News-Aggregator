import { useEffect, useState } from "react";
import { api } from "../api";
import type { PipelineRun, PipelineStatus } from "../types";

export default function Pipeline() {
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [runs, setRuns] = useState<PipelineRun[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const [nextStatus, nextRuns] = await Promise.all([api.pipelineStatus(), api.pipelineRuns()]);
      setStatus(nextStatus); setRuns(nextRuns);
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

  return (
    <div>
      <div className="page-head">
        <h2>Pipeline</h2>
      </div>

      {error && <p className="muted">{error}</p>}

      <div className="card" style={{ marginBottom: 28 }}>
        <div className="status-bar">
          <div className="stat">
            <div className="num">{status?.status ?? "—"}</div>
            <div className="lbl">Status</div>
          </div>
          <div className="stat">
            <div className="num">
              {status?.last_run ? new Date(status.last_run).toLocaleString() : "—"}
            </div>
            <div className="lbl">Last run</div>
          </div>
        </div>

        {status?.message && <p className="muted" style={{ marginTop: 12 }}>{status.message}</p>}

        <button
          className="btn primary"
          onClick={run}
          disabled={running}
          style={{ marginTop: 16 }}
        >
          {running ? "Running…" : "Run pipeline now"}
        </button>
      </div>
      <div className="pipeline-history"><div className="page-head"><h2>Recent station runs</h2></div>{runs.length === 0 ? <div className="empty">No scans recorded yet.</div> : <div className="run-list">{runs.map((run) => <div className="run-row" key={run.id}><span className={`run-state ${run.status}`}>{run.status}</span><div><b>{run.message || "Signal scan"}</b><small>Started {run.started_at ? new Date(run.started_at).toLocaleString() : "—"}</small></div><time>{run.finished_at ? `${run.fetched_articles} articles · ${run.digests_created} digests` : "In progress"}</time></div>)}</div>}</div>
    </div>
  );
}
