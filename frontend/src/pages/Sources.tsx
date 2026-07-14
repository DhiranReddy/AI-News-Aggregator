import { useEffect, useState } from "react";
import { api } from "../api";
import type { Source } from "../types";

export default function Sources() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({
    name: "",
    source_type: "rss",
    url: "",
    categories: "",
  });
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setSources(await api.sources());
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.createSource({
        name: form.name,
        source_type: form.source_type,
        url: form.url,
        categories: form.categories
          .split(",")
          .map((c) => c.trim())
          .filter(Boolean),
        enabled: true,
      });
      setForm({ name: "", source_type: "rss", url: "", categories: "" });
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

  return (
    <div>
      <div className="page-head">
        <h2>Sources</h2>
      </div>

      {error && <p className="muted">{error}</p>}

      <div className="card" style={{ marginBottom: 28 }}>
        <form onSubmit={add} className="row">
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
            <label>Categories (comma-separated)</label>
            <input
              className="input"
              value={form.categories}
              onChange={(e) => setForm({ ...form, categories: e.target.value })}
            />
          </div>
          <button className="btn primary" type="submit" style={{ marginTop: 18 }}>
            Add source
          </button>
        </form>
      </div>

      {loading ? (
        <p className="muted">Loading…</p>
      ) : sources.length === 0 ? (
        <div className="empty">No sources configured yet.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Type</th>
              <th>Health</th>
              <th>Enabled</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {sources.map((s) => (
              <tr key={s.id}>
                <td>
                  <strong>{s.name}</strong>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {s.url}
                  </div>
                </td>
                <td>{s.source_type}</td>
                <td>
                  <span
                    className={`pill ${
                      s.health_status === "healthy"
                        ? "ok"
                        : s.health_status === "unhealthy"
                        ? "bad"
                        : "warn"
                    }`}
                  >
                    {s.health_status || "unknown"}
                  </span>
                </td>
                <td>
                  <button className="btn" onClick={() => toggle(s)}>
                    {s.enabled ? "Enabled" : "Disabled"}
                  </button>
                </td>
                <td>
                  <button className="btn" onClick={() => remove(s.id)}>
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}