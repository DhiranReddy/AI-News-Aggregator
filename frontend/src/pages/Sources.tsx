import { useEffect, useState } from "react";
import { api } from "../api";
import type { Source } from "../types";

export default function Sources() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    name: "",
    source_type: "rss",
    url: "",
    categories: "",
  });

  async function load() {
    try {
      setSources(await api.sources());
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.createSource({
        name: form.name,
        source_type: form.source_type,
        url: form.url,
        categories: form.categories.split(",").map((c) => c.trim()).filter(Boolean),
        enabled: true,
      });
      setForm({ name: "", source_type: "rss", url: "", categories: "" });
      setShowForm(false);
      await load();
    } catch (e) {
      setError(String(e));
    }
  }

  async function remove(id: string) {
    await api.deleteSource(id);
    await load();
  }

  async function toggle(s: Source) {
    await api.updateSource(s.id, { enabled: !s.enabled });
    await load();
  }

  const healthColor = (status?: string) => {
    if (status === "healthy") return "ok";
    if (status === "unhealthy") return "bad";
    return "warn";
  };

  const healthyCount = sources.filter((s) => s.health_status === "healthy").length;
  const unhealthyCount = sources.filter((s) => s.health_status === "unhealthy").length;
  const totalArticles = sources.reduce((sum, s) => sum + (s.last_item_count || 0), 0);

  return (
    <div>
      <div className="sources-header">
        <h2>Sources</h2>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="pill ok">{healthyCount} healthy</span>
          {unhealthyCount > 0 && (
            <span className="pill bad">{unhealthyCount} unhealthy</span>
          )}
          <span className="pill" style={{ background: "#edf2df" }}>
            {totalArticles} articles
          </span>
          <button className="scan-button" onClick={() => setShowForm(!showForm)}>
            {showForm ? "Cancel" : "+ Add source"}
          </button>
        </div>
      </div>

      {error && <p className="muted">{error}</p>}

      {showForm && (
        <div className="card" style={{ marginBottom: 28 }}>
          <form onSubmit={add} className="row" style={{ flexWrap: "wrap" }}>
            <div className="field" style={{ flex: 2, marginBottom: 0 }}>
              <label>Name</label>
              <input
                className="input"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
              />
            </div>
            <div className="field" style={{ flex: 1, marginBottom: 0 }}>
              <label>Type</label>
              <select
                className="input"
                value={form.source_type}
                onChange={(e) => setForm({ ...form, source_type: e.target.value })}
              >
                <option value="rss">RSS</option>
                <option value="youtube">YouTube</option>
                <option value="web">Web</option>
              </select>
              {form.source_type === "web" && (
                <small className="field-help">
                  Scraped pages use heuristic extraction and default to lower trust in digest ranking.
                </small>
              )}
            </div>
            <div className="field" style={{ flex: 3, marginBottom: 0 }}>
              <label>URL</label>
              <input
                className="input"
                value={form.url}
                onChange={(e) => setForm({ ...form, url: e.target.value })}
                required
              />
            </div>
            <div className="field" style={{ flex: 2, marginBottom: 0 }}>
              <label>Categories</label>
              <input
                className="input"
                value={form.categories}
                onChange={(e) => setForm({ ...form, categories: e.target.value })}
                placeholder="tech, ai, research"
              />
            </div>
            <button className="btn primary" type="submit" style={{ marginTop: 18, height: 38 }}>
              Add source
            </button>
          </form>
        </div>
      )}

      {loading ? (
        <p className="muted">Loading…</p>
      ) : sources.length === 0 ? (
        <div className="empty">No sources configured yet.</div>
      ) : (
        <div className="source-grid">
          {sources.map((s) => (
            <div
              className="source-card"
              key={s.id}
              style={{ opacity: s.enabled ? 1 : 0.5 }}
            >
              <div className="source-card-top">
                <div className="source-card-title">
                  <h3>{s.name}</h3>
                  <div className="source-url">{s.url}</div>
                </div>
                <span className={`pill ${healthColor(s.health_status)}`}>
                  {s.health_status || "unknown"}
                </span>
              </div>

              <div className="source-categories">
                {(s.categories || []).map((cat) => (
                  <span key={cat}>{cat}</span>
                ))}
              </div>

              <div className="source-meta">
                <span>Type: {s.source_type}</span>
                {s.last_item_count !== undefined && s.last_item_count > 0 && (
                  <span>{s.last_item_count} items in last fetch</span>
                )}
                {s.last_fetch_at ? (
                  <span>Last fetch: {formatRelativeTime(s.last_fetch_at)}</span>
                ) : (
                  <span>Never fetched</span>
                )}
                {s.last_error && (
                  <span className="error-text" title={s.last_error}>
                    Error: {s.last_error.substring(0, 60)}
                    {s.last_error.length > 60 ? "…" : ""}
                  </span>
                )}
              </div>

              <div className="source-actions">
                <button className="btn" onClick={() => toggle(s)}>
                  {s.enabled ? "Disable" : "Enable"}
                </button>
                <button className="btn" onClick={() => remove(s.id)}>
                  Remove
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function formatRelativeTime(dateStr: string): string {
  const now = Date.now();
  const then = new Date(dateStr).getTime();
  if (isNaN(then)) return dateStr;
  const diffMs = now - then;
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "just now";
  if (diffMin < 60) return `${diffMin} min ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  return `${diffDay}d ago`;
}