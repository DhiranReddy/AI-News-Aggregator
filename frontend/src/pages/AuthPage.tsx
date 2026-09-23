import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";

type Mode = "login" | "register" | "forgot";

const tickerItems = ["OPENAI", "CHIP LABS", "RESEARCH", "PRODUCTS", "AGENTS", "POLICY"];

export default function AuthPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<Mode>("login");
  const [showAuth, setShowAuth] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const switchMode = (next: Mode) => {
    setMode(next);
    setError(null);
    setNotice(null);
  };

  const openAuth = (next: Mode) => {
    switchMode(next);
    setShowAuth(true);
  };

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else if (mode === "register") await register(email, password, name);
      else {
        await api.forgotPassword(email);
        setNotice(`If ${email} has an account, a reset link is on its way. It expires in an hour.`);
      }
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="landing-shell">
      <nav className="landing-nav">
        <a className="signal-brand" href="#top">
          <i>◉</i> VECTOR / DAILY
        </a>
        <div className="nav-links">
          <a href="#how">How it works</a>
          <a href="#preview">Your brief</a>
          <a href="#topics">Topics</a>
        </div>
        <div className="nav-actions">
          <button className="text-action" onClick={() => openAuth("login")}>
            Sign in
          </button>
          <button className="lime-button small" onClick={() => openAuth("register")}>
            Get your brief <span>↗</span>
          </button>
        </div>
      </nav>

      <main id="top">
        <section className="landing-hero">
          <div className="hero-copy">
            <div className="eyebrow">
              <span className="pulse-dot" /> YOUR PERSONAL AI BRIEFING
            </div>
            <h1>
              The AI world,
              <br />
              <em>distilled daily.</em>
            </h1>
            <p>
              Noise out. Clarity in. A smarter way to follow the people, breakthroughs and ideas moving artificial
              intelligence forward.
            </p>
            <div className="hero-actions">
              <button className="lime-button" onClick={() => openAuth("register")}>
                Build my feed <span>↗</span>
              </button>
              <a className="play-link" href="#how">
                <b>▶</b> See how it works
              </a>
            </div>
            <div className="hero-proof">
              <div className="avatars">
                <span>Y</span>
                <span>R</span>
                <span>A</span>
                <span>+</span>
              </div>
              <span>
                Trusted by curious minds
                <br />
                in 42 countries
              </span>
            </div>
          </div>
          <div className="hero-art">
            <img src="/signal-station.png" alt="Futuristic AI control station" />
            <div className="orbit orbit-one">
              SCANNING <b>◌</b>
            </div>
            <div className="orbit orbit-two">24/7</div>
          </div>
        </section>

        <section className="signal-strip" id="topics">
          <span className="strip-label">ON THE RADAR</span>
          <div className="ticker">
            <div className="ticker-track">
              {[...tickerItems, ...tickerItems, ...tickerItems].map((s, i) => (
                <span key={i}>✦ {s}</span>
              ))}
            </div>
          </div>
        </section>

        <section className="why-section" id="how">
          <div className="section-kicker">ONE PLACE. YOUR PERSPECTIVE.</div>
          <h2>
            Made for the way
            <br />
            your curiosity moves.
          </h2>
          <div className="feature-grid">
            <article>
              <span>01</span>
              <h3>Teach it your taste</h3>
              <p>Choose the companies, thinkers and topics you want in your orbit.</p>
            </article>
            <article>
              <span>02</span>
              <h3>Skip the static</h3>
              <p>We filter the chatter and surface the stories actually worth your time.</p>
            </article>
            <article>
              <span>03</span>
              <h3>Stay one step ahead</h3>
              <p>Get a clear brief whenever a real shift in the AI landscape happens.</p>
            </article>
          </div>
        </section>

        <section className="proof-section">
          <div className="proof-card">
            <span>03</span>
            <strong>Signal layers</strong>
            <p>Source trust, topic intent, and live relevance all feed the final brief.</p>
          </div>
          <div className="proof-card">
            <span>24/7</span>
            <strong>Always-on pulse</strong>
            <p>Your briefing stays current without forcing constant manual checking.</p>
          </div>
          <div className="proof-card">
            <span>1 click</span>
            <strong>To the source</strong>
            <p>Follow a story to the original reporting instead of getting stranded in summaries.</p>
          </div>
        </section>

        <section className="brief-section" id="preview">
          <div className="brief-copy">
            <span className="section-kicker">YOUR BRIEF, ON A GOOD DAY</span>
            <h2>
              A calmer way to
              <br />
              <em>keep up.</em>
            </h2>
            <p>
              Open one page, understand the shift, and decide where to go deeper. Every story includes the original
              source—no dead ends, no mystery rankings.
            </p>
            <div className="brief-notes">
              <div>
                <b>✦</b>
                <span>
                  <strong>Short by default</strong>Clear summaries before the rabbit hole.
                </span>
              </div>
              <div>
                <b>◌</b>
                <span>
                  <strong>Source-first</strong>One tap takes you to the original reporting.
                </span>
              </div>
            </div>
          </div>
          <div className="brief-preview">
            <div className="preview-top">
              <span>YOUR MORNING BRIEFING</span>
              <b>09:42</b>
            </div>
            <div className="preview-interest">
              TUNED TO <i>AI AGENTS</i>
              <i>RESEARCH</i>
            </div>
            <article>
              <span>01 / MODEL WATCH</span>
              <h3>Small, capable models are changing the economics of everyday AI.</h3>
              <p>The practical advantage is moving from benchmark to workflow.</p>
              <footer>
                The Decoder <b>Read story ↗</b>
              </footer>
            </article>
            <article>
              <span>02 / RESEARCH</span>
              <h3>A new way to make long-context reasoning feel less expensive.</h3>
              <footer>
                Import AI <b>Read story ↗</b>
              </footer>
            </article>
          </div>
        </section>

        <section className="landing-cta">
          <div>
            <span>READY WHEN YOU ARE</span>
            <h2>
              Build a feed that
              <br />
              <em>feels like yours.</em>
            </h2>
          </div>
          <div>
            <p>Start with a few topics. Change your mind whenever you like. We keep listening.</p>
            <button className="lime-button" onClick={() => openAuth("register")}>
              Start tuning in <span>↗</span>
            </button>
          </div>
        </section>

        <footer className="landing-footer">
          <a className="signal-brand" href="#top">
            <i>◉</i> VECTOR / DAILY
          </a>
          <span>Less noise. Better direction.</span>
          <a href="#top">Back to top ↑</a>
        </footer>
      </main>

      {showAuth && (
        <div className="auth-overlay" role="dialog" aria-modal="true">
          <div className="auth-panel">
            <button className="close-auth" onClick={() => setShowAuth(false)}>
              ×
            </button>
            <div className="auth-signal">VECTOR / DAILY</div>
            <h2>
              {mode === "login" ? "Welcome back." : mode === "register" ? "Find your daily vector." : "Reset your password."}
            </h2>
            <p>
              {mode === "login"
                ? "Your next useful idea is waiting."
                : mode === "register"
                  ? "Start with a feed built around your curiosity."
                  : "Tell us your address and we'll send a link to set a new one."}
            </p>
            <div className="mode-switch">
              <button className={mode === "login" ? "active" : ""} onClick={() => switchMode("login")}>
                Sign in
              </button>
              <button className={mode === "register" ? "active" : ""} onClick={() => switchMode("register")}>
                Create account
              </button>
            </div>
            {error && <div className="auth-error">{error}</div>}
            {notice && <div className="auth-notice">{notice}</div>}
            <form onSubmit={handleSubmit}>
              {mode === "register" && (
                <label>
                  Name
                  <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" />
                </label>
              )}
              <label>
                Email
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                />
              </label>
              {mode !== "forgot" && (
                <label>
                  Password
                  <input
                    type="password"
                    required
                    minLength={12}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 12 characters"
                  />
                </label>
              )}
              <button className="lime-button auth-submit" disabled={busy}>
                {busy
                  ? "Connecting…"
                  : mode === "login"
                    ? "Enter your briefing"
                    : mode === "register"
                      ? "Create my briefing"
                      : "Send reset link"}{" "}
                <span>↗</span>
              </button>
            </form>
            {mode === "login" ? (
              <button className="text-action auth-aside" onClick={() => switchMode("forgot")}>
                Forgot your password?
              </button>
            ) : mode === "forgot" ? (
              <button className="text-action auth-aside" onClick={() => switchMode("login")}>
                ← Back to sign in
              </button>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
