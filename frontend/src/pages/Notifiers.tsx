import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { formatRelativeTime } from "../format";
import type { NotificationAttempt, NotifierConfig, NotifierStatus } from "../types";

interface ChannelInfo {
  key: string;
  label: string;
  icon: string;
  description: string;
  howItHelps: string;
  fields: { name: string; label: string; type: string; placeholder: string; help: string }[];
}

const CHANNELS: ChannelInfo[] = [
  {
    key: "telegram",
    label: "Telegram",
    icon: "✈️",
    description: "Set up a Telegram bot and add your bot token and chat IDs.",
    howItHelps: "Your brief arrives as a compact message with the top stories and source links.",
    fields: [
      { name: "bot_token", label: "Bot Token", type: "password", placeholder: "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11", help: "From @BotFather after creating your bot." },
      { name: "chat_ids", label: "Chat IDs (comma-separated)", type: "text", placeholder: "-100123456789, -100987654321", help: "The person, group, or channel that should receive the brief." },
    ],
  },
  {
    key: "slack",
    label: "Slack",
    icon: "💬",
    description: "Create a Slack webhook in your workspace and paste the URL below.",
    howItHelps: "Each finished digest is posted to your chosen Slack channel with rich article links.",
    fields: [
      { name: "webhook_url", label: "Webhook URL", type: "password", placeholder: "https://hooks.slack.com/services/T00/B00/xxxxx", help: "Create an Incoming Webhook for the Slack channel where you want updates." },
    ],
  },
  {
    key: "discord",
    label: "Discord",
    icon: "🔊",
    description: "Create a Discord webhook in your server settings and paste the URL(s) below.",
    howItHelps: "Posts an embedded digest to one or more Discord channels in your server.",
    fields: [
      { name: "webhook_urls", label: "Webhook URL(s) (comma-separated)", type: "password", placeholder: "https://discord.com/api/webhooks/...", help: "Create webhooks in Server Settings → Integrations. Add multiple channels with commas." },
    ],
  },
  {
    key: "email",
    label: "Email",
    icon: "📧",
    description: "Receive your digest as a rich HTML email at your account address.",
    howItHelps: "Each finished digest lands in your inbox with summaries, images, and source links.",
    // No recipient field: the shared sending account only ever mails the
    // address you signed up with, so it can't be used to mail anyone else.
    fields: [],
  },
];

export default function Notifiers() {
  const { user } = useAuth();
  const [configs, setConfigs] = useState<NotifierConfig[]>([]);
  const [globalNotifiers, setGlobalNotifiers] = useState<NotifierStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<{ channel: string; msg: string } | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [attempts, setAttempts] = useState<NotificationAttempt[]>([]);

  async function loadConfigs() {
    try {
      setConfigs(await api.notifierConfigs());
      try {
        // Which channels this server can send through at all.
        setGlobalNotifiers(await api.globalNotifiers());
      } catch {
        setGlobalNotifiers([]);
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  async function loadAttempts() {
    try {
      setAttempts(await api.notificationAttempts(20));
    } catch {
      // Delivery history is supplementary; a failure here shouldn't block the page.
    }
  }

  useEffect(() => {
    loadConfigs();
    loadAttempts();
  }, []);

  function getConfig(channel: string): NotifierConfig | undefined {
    return configs.find((c) => c.channel === channel);
  }

  function getServerChannel(channel: string): NotifierStatus | undefined {
    return globalNotifiers.find((n) => n.name.toLowerCase() === channel && n.configured);
  }

  async function saveConfig(channel: string, configData: Record<string, unknown>) {
    setError(null);
    try {
      // Convert comma-separated strings to arrays for telegram chat_ids and discord webhook_urls
      const data = { ...configData };
      if (channel === "telegram" && typeof data.chat_ids === "string") {
        data.chat_ids = (data.chat_ids as string).split(",").map((s: string) => s.trim()).filter(Boolean);
      }
      if (channel === "discord" && typeof data.webhook_urls === "string") {
        data.webhook_urls = (data.webhook_urls as string).split(",").map((s: string) => s.trim()).filter(Boolean);
      }
      await api.upsertNotifierConfig(channel, { channel, config_data: data, enabled: true });
      await loadConfigs();
      setExpanded({ ...expanded, [channel]: false });
    } catch (e) {
      setError(String(e));
    }
  }

  async function deleteConfig(channel: string) {
    setError(null);
    try {
      await api.deleteNotifierConfig(channel);
      await loadConfigs();
    } catch (e) {
      setError(String(e));
    }
  }

  async function testChannel(channel: string) {
    setError(null);
    setTestResult(null);
    try {
      const res = await api.testNotifier(channel);
      setTestResult({ channel, msg: res.message });
      await loadAttempts();
    } catch (e) {
      setError(String(e));
    }
  }

  function toggleExpand(channel: string) {
    setExpanded({ ...expanded, [channel]: !expanded[channel] });
  }

  return (
    <div>
      <div className="page-head">
        <h2>Notifications</h2>
      </div>
      <p className="muted" style={{ marginBottom: 28 }}>
        Configure how you receive your AI-curated news digests.
      </p>

      {error && (
        <div className="card" style={{ marginBottom: 20, borderColor: "var(--danger)" }}>
          <p style={{ color: "var(--danger)" }}>{error}</p>
        </div>
      )}

      {testResult && (
        <div className="card" style={{ marginBottom: 20, borderColor: "var(--ok)" }}>
          <p style={{ color: "var(--ok)" }}>✅ {testResult.msg}</p>
        </div>
      )}

      {loading ? (
        <p className="muted">Loading…</p>
      ) : (
        <div className="notifier-grid">
          {CHANNELS.map((ch) => {
            const cfg = getConfig(ch.key);
            const serverCanSend = getServerChannel(ch.key) !== undefined;
            const isExpanded = expanded[ch.key] || false;
            const isToggleOnly = ch.fields.length === 0;

            return (
              <div className={`card notifier-card ${cfg ? "configured" : ""}`} key={ch.key}>
                <div className="notifier-header">
                  <div className="notifier-icon">{ch.icon}</div>
                  <div className="notifier-info">
                    <h3>{ch.label}</h3>
                  </div>
                  <div className="notifier-status">
                    {cfg ? (
                      <span className="pill ok">Configured</span>
                    ) : (
                      <span className="pill warn">Not set up</span>
                    )}
                  </div>
                </div>
                {/* Full width, not squeezed beside the pill in the header row. */}
                <p className="muted notifier-description">
                  {ch.key === "email" && user?.email
                    ? `Receive your digest as a rich HTML email at ${user.email}.`
                    : ch.description}
                </p>
                <div className="notifier-purpose"><b>How it helps</b><span>{ch.howItHelps}</span></div>

                {!cfg && ch.key === "email" && !serverCanSend && (
                  <p className="muted" style={{ fontSize: 12, margin: "0 0 14px" }}>
                    This server has no mail account configured, so email digests can't be sent yet.
                  </p>
                )}

                {cfg && ch.fields.length > 0 && (
                  <div className="configured-values">
                    <span>Saved configuration</span>
                    {ch.fields.map((field) => (
                      <div key={field.name}>
                        <b>{field.label}:</b>{" "}
                        <code>
                          {formatValue(cfg?.config_data?.[field.name])}
                        </code>
                      </div>
                    ))}
                  </div>
                )}

                {cfg && (
                  <div className="notifier-actions">
                    <button className="btn" onClick={() => testChannel(ch.key)}>
                      Send test
                    </button>
                    {/* Nothing to fill in for a channel with no fields (email
                        goes to your account address), so it's just on/off. */}
                    {!isToggleOnly && (
                      <button className="btn" onClick={() => toggleExpand(ch.key)}>
                        {isExpanded ? "Cancel" : "Edit"}
                      </button>
                    )}
                    <button className="btn" onClick={() => deleteConfig(ch.key)}>
                      {isToggleOnly ? "Turn off" : "Remove"}
                    </button>
                  </div>
                )}

                {!cfg && (
                  <div className="notifier-actions">
                    <button
                      className="btn primary"
                      disabled={isToggleOnly && !serverCanSend}
                      onClick={() => (isToggleOnly ? saveConfig(ch.key, {}) : toggleExpand(ch.key))}
                    >
                      {isToggleOnly ? "Turn on" : "Configure"}
                    </button>
                  </div>
                )}

                {isExpanded && !isToggleOnly && (
                  <NotifierForm
                    channel={ch}
                    initialData={(cfg?.config_data as Record<string, unknown>) || {}}
                    onSave={(data) => saveConfig(ch.key, data)}
                    onCancel={() => toggleExpand(ch.key)}
                  />
                )}
              </div>
            );
          })}
        </div>
      )}

      <div className="page-head" style={{ marginTop: 40 }}>
        <h2>Recent deliveries</h2>
      </div>
      {attempts.length === 0 ? (
        <p className="muted">No digest deliveries yet.</p>
      ) : (
        <div className="card" style={{ padding: 0 }}>
          <table className="attempts-table">
            <tbody>
              {attempts.map((a) => (
                <tr key={a.id}>
                  <td>
                    <span className={`pill ${a.success ? "ok" : "bad"}`}>
                      {a.success ? "Sent" : "Failed"}
                    </span>
                  </td>
                  <td>{a.channel}</td>
                  <td className="muted">{a.attempted_at ? formatRelativeTime(a.attempted_at) : ""}</td>
                  <td className="error-text">{a.error ? a.error.substring(0, 100) : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <AccountSection />
    </div>
  );
}

/** What the app keeps, and the way out. Both belong next to the delivery settings. */
function AccountSection() {
  const { user, logout } = useAuth();
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.deleteAccount(password);
      logout();
    } catch (err) {
      setError(String(err));
      setBusy(false);
    }
  }

  return (
    <>
      <div className="page-head" style={{ marginTop: 40 }}>
        <h2>Your account &amp; data</h2>
      </div>
      <div className="card">
        <p style={{ marginTop: 0 }}>
          Vector Daily stores your email address, the topics and sources you add, the briefings built for you,
          and the delivery details you enter above. Nothing is sold or shared, and briefings only go to the
          channels you set up yourself.
        </p>
        <p className="muted" style={{ fontSize: 13 }}>
          Signed in as {user?.email}.
        </p>
        {confirming ? (
          <form onSubmit={remove} className="field" style={{ maxWidth: 360 }}>
            <label>Confirm your password to delete everything</label>
            <input
              className="input"
              type="password"
              required
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Your password"
            />
            {error && <small className="error-text">{error}</small>}
            <div className="notifier-actions">
              <button className="btn danger" type="submit" disabled={busy}>
                {busy ? "Deleting…" : "Delete my account"}
              </button>
              <button className="btn" type="button" onClick={() => setConfirming(false)}>
                Keep my account
              </button>
            </div>
          </form>
        ) : (
          <button className="btn" onClick={() => setConfirming(true)}>
            Delete my account
          </button>
        )}
      </div>
    </>
  );
}

function NotifierForm({
  channel,
  initialData,
  onSave,
  onCancel,
}: {
  channel: ChannelInfo;
  initialData: Record<string, unknown>;
  onSave: (data: Record<string, unknown>) => void;
  onCancel: () => void;
}) {
  const [data, setData] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const field of channel.fields) {
      const val = initialData[field.name];
      if (Array.isArray(val)) {
        init[field.name] = val.join(", ");
      } else if (typeof val === "string") {
        init[field.name] = val;
      } else {
        init[field.name] = "";
      }
    }
    return init;
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    onSave(data);
  }

  return (
    <form onSubmit={handleSubmit} className="notifier-form">
      {channel.fields.map((field) => (
        <div className="field" key={field.name}>
          <label>{field.label}</label>
          <input
            className="input"
            type={field.type}
            value={data[field.name] || ""}
            onChange={(e) => setData({ ...data, [field.name]: e.target.value })}
            placeholder={field.placeholder}
            required
          />
          <small className="field-help">{field.help}{typeof initialData[field.name] === "string" && String(initialData[field.name]).includes("****") ? " Leave this unchanged to keep the saved secret." : ""}</small>
        </div>
      ))}
      <div className="notifier-form-actions">
        <button className="btn primary" type="submit">
          Save
        </button>
        <button className="btn" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function formatValue(value: unknown): string {
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "string" && value) return value;
  return "Not provided";
}
