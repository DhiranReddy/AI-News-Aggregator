import { useState } from "react";
import { useAuth } from "../auth";

const signals = ["OPENAI", "CHIP LABS", "RESEARCH", "PRODUCTS", "AGENTS", "POLICY"];

export default function AuthPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [showAuth, setShowAuth] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const openAuth = (next: "login" | "register") => {
    setMode(next); setError(null); setShowAuth(true);
  };
  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault(); setError(null); setBusy(true);
    try { mode === "login" ? await login(email, password) : await register(email, password, name); }
    catch (err) { setError(String(err)); } finally { setBusy(false); }
  }

  return <div className="landing-shell">
    <nav className="landing-nav">
      <a className="signal-brand" href="#top"><i>◉</i> SIGNAL / AI</a>
      <div className="nav-links"><a href="#how">How it works</a><a href="#signals">Signals</a></div>
      <div className="nav-actions"><button className="text-action" onClick={() => openAuth("login")}>Sign in</button><button className="lime-button small" onClick={() => openAuth("register")}>Get your brief <span>↗</span></button></div>
    </nav>
    <main id="top">
      <section className="landing-hero">
        <div className="hero-copy">
          <div className="eyebrow"><span className="pulse-dot" /> YOUR PERSONAL SIGNAL STATION</div>
          <h1>The AI world,<br /><em>tuned to you.</em></h1>
          <p>Noise out. Signal in. A smarter way to follow the people, breakthroughs and ideas moving artificial intelligence forward.</p>
          <div className="hero-actions"><button className="lime-button" onClick={() => openAuth("register")}>Build my feed <span>↗</span></button><a className="play-link" href="#how"><b>▶</b> See how it works</a></div>
          <div className="hero-proof"><div className="avatars"><span>Y</span><span>R</span><span>A</span><span>+</span></div><span>Trusted by curious minds<br />in 42 countries</span></div>
        </div>
        <div className="hero-art"><img src="/signal-station.png" alt="Futuristic AI signal station" /><div className="orbit orbit-one">SCANNING <b>◌</b></div><div className="orbit orbit-two">24/7</div></div>
      </section>
      <section className="signal-strip" id="signals"><span className="strip-label">LIVE SIGNAL</span><div className="ticker"><div className="ticker-track">{[...signals, ...signals, ...signals].map((s, i) => <span key={i}>✦ {s}</span>)}</div></div></section>
      <section className="why-section" id="how"><div className="section-kicker">ONE PLACE. YOUR PERSPECTIVE.</div><h2>Made for the way<br />your curiosity moves.</h2><div className="feature-grid"><article><span>01</span><h3>Teach it your taste</h3><p>Choose the companies, thinkers and topics you want in your orbit.</p></article><article><span>02</span><h3>Skip the static</h3><p>We filter the chatter and surface the stories actually worth your time.</p></article><article><span>03</span><h3>Stay one step ahead</h3><p>Get a clear brief whenever a real shift in the AI landscape happens.</p></article></div></section>
    </main>
    {showAuth && <div className="auth-overlay" role="dialog" aria-modal="true"><div className="auth-panel"><button className="close-auth" onClick={() => setShowAuth(false)}>×</button><div className="auth-signal">SIGNAL / AI</div><h2>{mode === "login" ? "Welcome back." : "Find your signal."}</h2><p>{mode === "login" ? "Your next useful idea is waiting." : "Start with a feed built around your curiosity."}</p><div className="mode-switch"><button className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>Sign in</button><button className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>Create account</button></div>{error && <div className="auth-error">{error}</div>}<form onSubmit={handleSubmit}>{mode === "register" && <label>Name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" /></label>}<label>Email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></label><label>Password<input type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 6 characters" /></label><button className="lime-button auth-submit" disabled={busy}>{busy ? "Connecting…" : mode === "login" ? "Enter your station" : "Create my signal"} <span>↗</span></button></form></div></div>}
  </div>;
}
