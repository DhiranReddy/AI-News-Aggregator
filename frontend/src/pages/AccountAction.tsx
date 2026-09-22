import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

/** The two pages reached from an email link: confirm an address, or set a new password. */
export default function AccountAction() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const { logout } = useAuth();
  const token = new URLSearchParams(search).get("token") ?? "";
  const isReset = pathname.startsWith("/reset-password");

  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  // React 18 runs effects twice in dev; the token is single use.
  const verified = useRef(false);

  useEffect(() => {
    if (isReset || verified.current) return;
    verified.current = true;
    if (!token) {
      setError("That link is missing its token. Open the most recent email.");
      return;
    }
    api
      .verifyEmail(token)
      .then(() => setDone("Your email is confirmed — briefings can reach you now."))
      .catch((err) => setError(String(err)));
  }, [isReset, token]);

  async function submitReset(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.resetPassword(token, password);
      logout(); // the reset ended every existing session, including this one
      setDone("Password changed. Sign in with the new one.");
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-overlay static">
      <div className="auth-panel">
        <div className="auth-signal">VECTOR / DAILY</div>
        <h2>
          {isReset
            ? "Set a new password."
            : done
              ? "Email confirmed."
              : error
                ? "That link didn't work."
                : "Confirming your email."}
        </h2>
        {error && <div className="auth-error">{error}</div>}
        {done && <div className="auth-notice">{done}</div>}

        {isReset && !done && (
          <form onSubmit={submitReset}>
            <label>
              New password
              <input
                type="password"
                required
                minLength={12}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 12 characters"
              />
            </label>
            <button className="lime-button auth-submit" disabled={busy || !token}>
              {busy ? "Saving…" : "Save password"} <span>↗</span>
            </button>
          </form>
        )}

        {!isReset && !error && !done && <p>One moment…</p>}

        {(done || error) && (
          <button className="text-action auth-aside" onClick={() => navigate("/")}>
            ← Back to Vector Daily
          </button>
        )}
      </div>
    </div>
  );
}
