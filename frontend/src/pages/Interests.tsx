import { useEffect, useState } from "react";
import { api } from "../api";
import type { Interest } from "../types";

export default function Interests() {
  const [interests, setInterests] = useState<Interest[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({
    name: "",
    keywords: "",
  });
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setInterests(await api.interests());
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
      await api.createInterest({
        name: form.name,
        keywords: form.keywords
          .split(",")
          .map((k) => k.trim())
          .filter(Boolean),
        enabled: true,
      });
      setForm({ name: "", keywords: "" });
      await load();
    } catch (e) {
      setError(String(e));
    }
  }

  async function remove(id: string) {
    await api.deleteInterest(id);
    await load();
  }

  async function toggle(i: Interest) {
    await api.updateInterest(i.id!, { enabled: !i.enabled });
    await load();
  }

  return (
    <div>
      <div className="page-head">
        <h2>Interests</h2>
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
          <div className="field" style={{ flex: 3, marginBottom: 0 }}>
            <label>Keywords (comma-separated)</label>
            <input
              className="input"
              value={form.keywords}
              onChange={(e) => setForm({ ...form, keywords: e.target.value })}
              placeholder="ai, machine learning, llm"
            />
          </div>
          <button className="btn primary" type="submit" style={{ marginTop: 18 }}>
            Add interest
          </button>
        </form>
      </div>

      {loading ? (
        <p className="muted">Loading…</p>
      ) : interests.length === 0 ? (
        <div className="empty">No interests configured yet.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Keywords</th>
              <th>Enabled</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {interests.map((i) => (
              <tr key={i.id}>
                <td>
                  <strong>{i.name}</strong>
                </td>
                <td className="muted">{i.keywords.join(", ")}</td>
                <td>
                  <button className="btn" onClick={() => toggle(i)}>
                    {i.enabled ? "Enabled" : "Disabled"}
                  </button>
                </td>
                <td>
                  <button className="btn" onClick={() => remove(i.id!)}>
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