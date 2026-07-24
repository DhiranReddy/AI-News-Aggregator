import { useEffect, useState } from "react";
import { api } from "../api";
import { titleCase } from "../format";
import type { Interest } from "../types";

export default function Interests() {
  const [interests, setInterests] = useState<Interest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ name: "", keywords: "" });

  async function load() {
    try {
      setInterests(await api.interests());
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
      await api.createInterest({
        name: form.name,
        keywords: form.keywords.split(",").map((k) => k.trim()).filter(Boolean),
        enabled: true,
      });
      setForm({ name: "", keywords: "" });
      setShowForm(false);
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
      <div className="interests-header">
        <h2>My interests</h2>
        <button className="scan-button" onClick={() => setShowForm(!showForm)}>
          {showForm ? "Cancel" : "+ Add interest"}
        </button>
      </div>

      {error && <p className="muted">{error}</p>}

      {showForm && (
        <div className="card" style={{ marginBottom: 28 }}>
          <form onSubmit={add} className="interest-form-row">
            <div className="field" style={{ flex: 1 }}>
              <label>Interest name</label>
              <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. AI Agents" required />
            </div>
            <div className="field" style={{ flex: 2 }}>
              <label>Keywords (comma-separated)</label>
              <input className="input" value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} placeholder="agents, autonomous, tool use, planning" />
            </div>
            <button className="btn primary" type="submit" style={{ height: 38 }}>
              Add
            </button>
          </form>
        </div>
      )}

      {loading ? (
        <p className="muted">Loading…</p>
      ) : interests.length === 0 ? (
        <div className="empty">
          No interests configured yet. Add topics to tune your digests.
        </div>
      ) : (
        <div className="interest-grid">
          {interests.map((i) => (
            <div className={`interest-card ${!i.enabled ? "muted" : ""}`} key={i.id} style={!i.enabled ? { opacity: 0.55 } : {}}>
              <h3>{titleCase(i.name)}</h3>
              <div className="interest-keywords">
                {i.keywords.map((kw) => (
                  <span key={kw}>{kw}</span>
                ))}
              </div>
              <div className="interest-card-actions">
                <button className="btn" onClick={() => toggle(i)}>
                  {i.enabled ? "Pause" : "Resume"}
                </button>
                <button className="btn" onClick={() => remove(i.id!)}>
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