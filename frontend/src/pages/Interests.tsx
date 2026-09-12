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

  const interestSignals = interests.map((interest, index) => ({
    ...interest,
    intensity: Math.min(100, 35 + (interest.keywords.length || 1) * 12 + (interest.enabled ? 18 : 0) + index * 3),
    status: interest.enabled ? "Active" : "Paused",
  }));
  const activeInterests = interestSignals.filter((interest) => interest.enabled);
  const strategySummary = [
    {
      label: "Active themes",
      value: String(activeInterests.length),
      detail: activeInterests.length > 0 ? "topics actively weighting the briefing" : "no themes are currently shaping the digest",
      accent: "#d6ff3f",
    },
    {
      label: "Coverage depth",
      value: `${Math.min(99, activeInterests.reduce((sum, interest) => sum + interest.intensity, 0) / Math.max(1, activeInterests.length) || 0).toFixed(0)}%`,
      detail: activeInterests.length > 0 ? "signal intensity across your current focus" : "build your interest stack to improve ranking",
      accent: "#7dd3fc",
    },
    {
      label: "Priority lane",
      value: activeInterests[0] ? titleCase(activeInterests[0].name) : "Unassigned",
      detail: activeInterests[0] ? "highest-weight theme in the current brief" : "set a primary focus to sharpen curation",
      accent: "#7dd3fc",
    },
  ];

  return (
    <div>
      <div className="interests-header">
        <h2>My interests</h2>
        <button className="scan-button" onClick={() => setShowForm(!showForm)}>
          {showForm ? "Cancel" : "+ Add interest"}
        </button>
      </div>

      <section
        className="card"
        style={{
          marginBottom: 18,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(238,233,225,0.96))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#94a3b8" }}>
              Interest signal
            </div>
            <h3 style={{ margin: "6px 0 0" }}>How your themes are shaping the brief</h3>
          </div>
          <div style={{ color: "#cbd5e1", fontSize: 13 }}>
            Stronger interests produce higher-priority signal in your feed.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {strategySummary.map((item) => (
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
              Theme strength
            </div>
            <h3 style={{ margin: "6px 0 0" }}>Your current signal mix</h3>
          </div>
          <div style={{ color: "#cbd5e1", fontSize: 13 }}>
            Each active theme influences what rises to the top of your digest.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {interestSignals.slice(0, 4).map((interest) => (
            <div key={interest.id} style={{ border: "1px solid rgba(23,37,52,0.18)", background: "rgba(255,255,255,0.2)", borderRadius: 16, padding: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#94a3b8" }}>{interest.status}</div>
                <div style={{ fontSize: 12, fontWeight: 700, color: "#d6ff3f" }}>{interest.intensity.toFixed(0)}%</div>
              </div>
              <div style={{ fontSize: 22, fontWeight: 800, marginTop: 10 }}>{titleCase(interest.name)}</div>
              <div style={{ height: 9, borderRadius: 999, overflow: "hidden", background: "rgba(23,37,52,0.08)", marginTop: 12 }}>
                <div
                  style={{
                    width: `${interest.intensity}%`,
                    height: "100%",
                    borderRadius: 999,
                    background: "linear-gradient(90deg, #d6ff3f, #7dd3fc)",
                  }}
                />
              </div>
              <p style={{ margin: "10px 0 0", color: "#cbd5e1", lineHeight: 1.5, fontSize: 12 }}>
                {interest.keywords.length} keyword signals guiding the brief
              </p>
            </div>
          ))}
        </div>
      </section>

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