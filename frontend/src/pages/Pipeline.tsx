import { useEffect, useState } from "react";
import { api } from "../api";
import type { PipelineStatus } from "../types";

export default function Pipeline() {
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setStatus(await api.pipelineStatus());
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
    </div>
  );
}