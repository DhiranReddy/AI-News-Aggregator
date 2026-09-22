import { useEffect, useState } from "react";
import { Routes, Route, NavLink, useLocation } from "react-router-dom";
import { api } from "./api";
import { trackPageView } from "./analytics";
import { useAuth } from "./auth";
import Dashboard from "./pages/Dashboard";
import Sources from "./pages/Sources";
import Interests from "./pages/Interests";
import Pipeline from "./pages/Pipeline";
import Notifiers from "./pages/Notifiers";
import Library from "./pages/Library";
import AuthPage from "./pages/AuthPage";
import AccountAction from "./pages/AccountAction";

const navLinks = [
  { to: "/", label: "Home", icon: "◈", end: true },
  { to: "/library", label: "Briefing library", icon: "▤" },
  { to: "/interests", label: "My interests", icon: "◌" },
  { to: "/sources", label: "Sources", icon: "⌁" },
  { to: "/pipeline", label: "Digest engine", icon: "✦" },
  { to: "/notifiers", label: "Dispatch", icon: "↗" },
];

/** Prompt shown until the account's address is confirmed; email digests wait on it. */
function VerifyBanner({ email }: { email: string }) {
  const [state, setState] = useState<"idle" | "sending" | "sent" | "failed">("idle");

  async function resend() {
    setState("sending");
    try {
      await api.resendVerification();
      setState("sent");
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="verify-banner">
      <span>
        <b>Confirm your email.</b> We sent a link to {email}. Until you open it, briefings can't be emailed to you.
      </span>
      {state === "sent" ? (
        <em>Link sent — check your inbox.</em>
      ) : (
        <button onClick={resend} disabled={state === "sending"}>
          {state === "sending" ? "Sending…" : state === "failed" ? "Try again" : "Resend link"}
        </button>
      )}
    </div>
  );
}

export default function App() {
  const { user, logout, loading } = useAuth();
  const [apiStatus, setApiStatus] = useState<"checking" | "ready" | "offline">("checking");
  const { pathname } = useLocation();

  // Client-side navigation doesn't reload the page, so report each route.
  useEffect(() => {
    trackPageView(pathname);
  }, [pathname]);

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
  // Reached from an email link, so it has to work signed in or out.
  if (pathname === "/verify-email" || pathname === "/reset-password") return <AccountAction />;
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
        {!user.email_verified && <VerifyBanner email={user.email} />}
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
