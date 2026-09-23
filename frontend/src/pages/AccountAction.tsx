import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

/** The page reached from a password-reset email. */
export default function AccountAction() {
  const { search } = useLocation();
  const navigate = useNavigate();
  const { logout } = useAuth();
  const token = new URLSearchParams(search).get("token") ?? "";

  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.resetPassword(token, password);
      logout(); // the reset ended every existing session, including this one
      setDone(true);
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
        <h2>{done ? "Password changed." : "Set a new password."}</h2>
        {error && <div className="auth-error">{error}</div>}
        {done && <div className="auth-notice">Sign in with your new password.</div>}

        {!done && (
          <form onSubmit={submit}>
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

        <button className="text-action auth-aside" onClick={() => navigate("/")}>
          ← Back to Vector Daily
        </button>
      </div>
    </div>
  );
}
