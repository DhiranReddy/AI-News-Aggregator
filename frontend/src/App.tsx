import { Routes, Route, NavLink } from "react-router-dom";
import { useAuth } from "./auth";
import Dashboard from "./pages/Dashboard";
import Sources from "./pages/Sources";
import Interests from "./pages/Interests";
import Pipeline from "./pages/Pipeline";
import Notifiers from "./pages/Notifiers";
import AuthPage from "./pages/AuthPage";

const navLinks = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/sources", label: "Sources" },
  { to: "/interests", label: "Interests" },
  { to: "/pipeline", label: "Pipeline" },
  { to: "/notifiers", label: "Notifications" },
];

export default function App() {
  const { user, logout, loading } = useAuth();

  if (loading) {
    return (
      <div className="app-loading">
        <div className="brand">
          AI <span>News</span>
        </div>
        <p className="muted">Loading…</p>
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          AI <span>News</span>
        </div>
        <div className="brand-sub">Curated by AI, delivered everywhere</div>
        <nav className="nav">
          {navLinks.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.end}
              className={({ isActive }) => (isActive ? "active" : "")}
            >
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="sidebar-user">
            <span className="sidebar-user-avatar">
              {user.email.charAt(0).toUpperCase()}
            </span>
            <span className="sidebar-user-email">{user.email}</span>
          </div>
          <button className="btn sidebar-logout" onClick={logout}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="content">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/interests" element={<Interests />} />
          <Route path="/pipeline" element={<Pipeline />} />
          <Route path="/notifiers" element={<Notifiers />} />
        </Routes>
      </main>
    </div>
  );
}