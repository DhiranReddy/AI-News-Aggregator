import { useEffect, useState } from "react";
import { Routes, Route, NavLink } from "react-router-dom";
import { api } from "./api";
import { useAuth } from "./auth";
import Dashboard from "./pages/Dashboard";
import Sources from "./pages/Sources";
import Interests from "./pages/Interests";
import Pipeline from "./pages/Pipeline";
import Notifiers from "./pages/Notifiers";
import Library from "./pages/Library";
import AuthPage from "./pages/AuthPage";

const navLinks = [
  { to: "/", label: "Home", icon: "◈", end: true },
  { to: "/library", label: "Briefing library", icon: "▤" },
  { to: "/interests", label: "My interests", icon: "◌" },
  { to: "/sources", label: "Sources", icon: "⌁" },
  { to: "/pipeline", label: "Digest engine", icon: "✦" },
  { to: "/notifiers", label: "Dispatch", icon: "↗" },
];

export default function App() {
  const { user, logout, loading } = useAuth();
  const [apiStatus, setApiStatus] = useState<"checking" | "ready" | "offline">("checking");
  const briefingPulse = [
    { label: "Briefing pulse", value: "94%", detail: "signal quality is strong" },
    { label: "Lead theme", value: "AI + policy", detail: "highest weight today" },
    { label: "Next dispatch", value: "08:30", detail: "morning digest queued" },
  ];

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    const check = () => {
      api.health()
        .then((health) => {
          if (!cancelled) setApiStatus(health.database === "connected" ? "ready" : "offline");
        })
        .catch(() => {
          if (!cancelled) setApiStatus("offline");
        });
    };
    check();
    const timer = window.setInterval(check, 30000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [user]);

  if (loading) {
    return (
      <div className="app-loading">
        <div className="signal-brand"><i>◉</i> VECTOR / DAILY</div>
      </div>
    );
  }
  if (!user) return <AuthPage />;

  return (
    <div className="app">
      <aside className="sidebar">
        <div>
          <div className="signal-brand"><i>◉</i> VECTOR / DAILY</div>
          <div className="station-name">YOUR DAILY AI BRIEFING</div>
        </div>
        <nav className="nav">
          {navLinks.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => (isActive ? "active" : "")}>
              <i>{l.icon}</i>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className={`api-status ${apiStatus}`}>
            <span />
            API {apiStatus === "ready" ? "ready" : apiStatus === "offline" ? "offline" : "checking"}
          </div>
          <div className="sidebar-user">
            <span className="sidebar-user-avatar">{user.email.charAt(0).toUpperCase()}</span>
            <span>
              <b>{user.email.split("@")[0]}</b>
              <small>Daily navigator</small>
            </span>
          </div>
          <button className="sidebar-logout" onClick={logout}>
            Sign out <span>↗</span>
          </button>
        </div>
      </aside>
      <main className="content">
        <section
          className="card"
          style={{
            marginBottom: 18,
            padding: 18,
            background: "linear-gradient(135deg, rgba(15,23,42,0.82), rgba(59,130,246,0.08))",
            borderColor: "rgba(125,211,252,0.42)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
            <div>
              <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#94a3b8" }}>
                Command center
              </div>
              <h3 style={{ margin: "6px 0 0" }}>Your briefing is running with strong signal coverage.</h3>
            </div>
            <div style={{ color: "#cbd5e1", fontSize: 13 }}>AI brief strategy · live</div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
            {briefingPulse.map((item) => (
              <div key={item.label} style={{ border: "1px solid rgba(148,163,184,0.2)", background: "rgba(15,23,42,0.5)", borderRadius: 16, padding: 14 }}>
                <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#94a3b8" }}>{item.label}</div>
                <div style={{ fontSize: 26, fontWeight: 800, marginTop: 10, color: "#d6ff3f" }}>{item.value}</div>
                <p style={{ margin: "8px 0 0", color: "#cbd5e1", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
              </div>
            ))}
          </div>
        </section>

        <section
          className="card"
          style={{
            marginBottom: 18,
            padding: 18,
            background: "linear-gradient(135deg, rgba(15,23,42,0.76), rgba(168,85,247,0.08))",
            borderColor: "rgba(196,181,253,0.38)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
            <div>
              <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#94a3b8" }}>
                Why it stands out
              </div>
              <h3 style={{ margin: "6px 0 0" }}>A premium briefing system, not just another feed</h3>
            </div>
            <div style={{ color: "#cbd5e1", fontSize: 13 }}>Built to feel decisive, curated, and operational.</div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
            {[
              {
                title: "Signal-first",
                text: "The brief priorities what matters now instead of dumping every story equally.",
              },
              {
                title: "Personalized",
                text: "Interests, source trust, and reading patterns shape the final briefing for each user.",
              },
              {
                title: "Decision-ready",
                text: "Every screen is designed to help someone understand the story, the risk, and the action.",
              },
            ].map((item) => (
              <div key={item.title} style={{ border: "1px solid rgba(148,163,184,0.2)", background: "rgba(15,23,42,0.52)", borderRadius: 16, padding: 14 }}>
                <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#94a3b8" }}>{item.title}</div>
                <p style={{ margin: "10px 0 0", color: "#e2e8f0", lineHeight: 1.6, fontSize: 13 }}>{item.text}</p>
              </div>
            ))}
          </div>
        </section>

        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/library" element={<Library />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/interests" element={<Interests />} />
          <Route path="/pipeline" element={<Pipeline />} />
          <Route path="/notifiers" element={<Notifiers />} />
        </Routes>
      </main>
    </div>
  );
}
