import { useEffect, useState } from "react";
import { api } from "../api";
import { formatRelativeTime } from "../format";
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
  const activeCategories = [...new Set(sources.flatMap((s) => s.categories || []))];
  const topSources = [...sources]
    .sort((a, b) => (Number(b.trust_weight || 0) + (b.last_item_count || 0) * 0.1) - (Number(a.trust_weight || 0) + (a.last_item_count || 0) * 0.1))
    .slice(0, 3);
  const coverageSnapshot = [
    {
      label: "Healthy coverage",
      value: `${healthyCount}`,
      detail: healthyCount > 0 ? "sources are delivering clean, fresh signals" : "no healthy feeds are active yet",
      accent: "#d6ff3f",
    },
    {
      label: "Category spread",
      value: `${activeCategories.length}`,
      detail: activeCategories.length > 0 ? "active topic clusters in the brief" : "add categories to widen the briefing",
      accent: "#7dd3fc",
    },
    {
      label: "Article velocity",
      value: `${totalArticles}`,
      detail: totalArticles > 0 ? "new items available for the next scan" : "awaiting first source fetch",
      accent: "#d6ff3f",
    },
  ];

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

      <section
        className="card"
        style={{
          marginBottom: 18,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(237,232,224,0.96))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#94a3b8" }}>
              Coverage snapshot
            </div>
            <h3 style={{ margin: "6px 0 0" }}>A real-time read on source quality and breadth</h3>
          </div>
          <div style={{ color: "#cbd5e1", fontSize: 13 }}>
            The brief only stays strong when the feeding stack remains healthy and diverse.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {coverageSnapshot.map((item) => (
            <div key={item.label} style={{ border: "1px solid rgba(23,37,52,0.18)", background: "rgba(255,255,255,0.18)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#94a3b8" }}>{item.label}</div>
              <div style={{ fontSize: 26, fontWeight: 800, marginTop: 10, color: item.accent }}>{item.value}</div>
              <p style={{ margin: "8px 0 0", color: "#cbd5e1", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 24,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(236,231,223,0.96))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#94a3b8" }}>
              Source trust
            </div>
            <h3 style={{ margin: "6px 0 0" }}>Which sources are shaping the signal</h3>
          </div>
          <div style={{ color: "#cbd5e1", fontSize: 13 }}>
            Signal quality is weighted by source freshness, health, and trust.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          {topSources.map((source) => {
            const trustScore = Math.min(99, Math.round(((source.trust_weight || 1) * 50) + ((source.health_status === "healthy" ? 25 : 0) + (source.last_item_count || 0) * 0.8)));
            return (
              <div key={source.id} style={{ border: "1px solid rgba(23,37,52,0.18)", background: "rgba(255,255,255,0.18)", borderRadius: 16, padding: 14 }}>
                <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#94a3b8" }}>{source.name}</div>
                <div style={{ fontSize: 24, fontWeight: 800, marginTop: 10, color: "#d6ff3f" }}>{trustScore}%</div>
                <div style={{ height: 9, borderRadius: 999, overflow: "hidden", background: "rgba(23,37,52,0.08)", marginTop: 12 }}>
                  <div
                    style={{
                      width: `${trustScore}%`,
                      height: "100%",
                      borderRadius: 999,
                      background: "linear-gradient(90deg, #d6ff3f, #7dd3fc)",
                    }}
                  />
                </div>
                <p style={{ margin: "10px 0 0", color: "#cbd5e1", lineHeight: 1.5, fontSize: 12 }}>
                  {source.source_type.toUpperCase()} · {source.health_status || "unknown"}
                </p>
              </div>
            );
          })}
        </div>
      </section>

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
