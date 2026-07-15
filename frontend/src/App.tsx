import { Routes, Route, NavLink } from "react-router-dom";
import { useAuth } from "./auth";
import Dashboard from "./pages/Dashboard";
import Sources from "./pages/Sources";
import Interests from "./pages/Interests";
import Pipeline from "./pages/Pipeline";
import Notifiers from "./pages/Notifiers";
import Library from "./pages/Library";
import AuthPage from "./pages/AuthPage";

const navLinks = [{ to: "/", label: "Home", icon: "◈", end: true }, { to: "/library", label: "Signal library", icon: "▤" }, { to: "/interests", label: "My interests", icon: "◌" }, { to: "/sources", label: "Sources", icon: "⌁" }, { to: "/pipeline", label: "Signal engine", icon: "✦" }, { to: "/notifiers", label: "Dispatch", icon: "↗" }];
export default function App() {
  const { user, logout, loading } = useAuth();
  if (loading) return <div className="app-loading"><div className="signal-brand"><i>◉</i> SIGNAL / AI</div></div>;
  if (!user) return <AuthPage />;
  return <div className="app"><aside className="sidebar"><div><div className="signal-brand"><i>◉</i> SIGNAL / AI</div><div className="station-name">YOUR SIGNAL STATION</div></div><nav className="nav">{navLinks.map((l) => <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => isActive ? "active" : ""}><i>{l.icon}</i>{l.label}</NavLink>)}</nav><div className="sidebar-footer"><div className="sidebar-user"><span className="sidebar-user-avatar">{user.email.charAt(0).toUpperCase()}</span><span><b>{user.email.split("@")[0]}</b><small>Signal operator</small></span></div><button className="sidebar-logout" onClick={logout}>Sign out <span>↗</span></button></div></aside><main className="content"><Routes><Route path="/" element={<Dashboard />} /><Route path="/library" element={<Library />} /><Route path="/sources" element={<Sources />} /><Route path="/interests" element={<Interests />} /><Route path="/pipeline" element={<Pipeline />} /><Route path="/notifiers" element={<Notifiers />} /></Routes></main></div>;
}
