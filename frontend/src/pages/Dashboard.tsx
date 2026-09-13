import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatRelativeTime, titleCase } from "../format";
import type { Article, Digest, Health, Interest, PipelineRun, PipelineStatus } from "../types";

type BriefModeKey = "high-signal" | "balanced" | "deep-dive";
type ScheduleKey = "morning" | "midday" | "evening";
type TimezoneKey = "UTC-08" | "UTC-05" | "UTC+00" | "UTC+01" | "UTC+05:30" | "UTC+09";

const BRIEF_MODES: Array<{ key: BriefModeKey; label: string; summary: string; accent: string }> = [
  { key: "high-signal", label: "High signal", summary: "Fast read, top stories only.", accent: "#d6ff3f" },
  { key: "balanced", label: "Balanced", summary: "The day’s best mix of headline and context.", accent: "#7dd3fc" },
  { key: "deep-dive", label: "Deep dive", summary: "More context, fewer but richer stories.", accent: "#7dd3fc" },
];

const BRIEF_SCHEDULES: Array<{ key: ScheduleKey; label: string; time: string; summary: string; accent: string }> = [
  { key: "morning", label: "Morning brief", time: "7:30 AM", summary: "Before the day starts, with the most important moves highlighted.", accent: "#d6ff3f" },
  { key: "midday", label: "Midday brief", time: "12:30 PM", summary: "A quick reset for the lunch-hour fast scan.", accent: "#7dd3fc" },
  { key: "evening", label: "Evening brief", time: "6:45 PM", summary: "A calmer recap of what changed while you were away.", accent: "#7dd3fc" },
];

const TIMEZONES: Array<{ key: TimezoneKey; label: string; offset: string }> = [
  { key: "UTC-08", label: "Pacific Time", offset: "UTC-08:00" },
  { key: "UTC-05", label: "Eastern Time", offset: "UTC-05:00" },
  { key: "UTC+00", label: "London", offset: "UTC+00:00" },
  { key: "UTC+01", label: "Berlin", offset: "UTC+01:00" },
  { key: "UTC+05:30", label: "India", offset: "UTC+05:30" },
  { key: "UTC+09", label: "Tokyo", offset: "UTC+09:00" },
];

export default function Dashboard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [digests, setDigests] = useState<Digest[]>([]);
  const [recentArticles, setRecentArticles] = useState<Article[]>([]);
  const [interests, setInterests] = useState<Interest[]>([]);
  const [latestRun, setLatestRun] = useState<PipelineRun | null>(null);
  const [newInterest, setNewInterest] = useState("");
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loadingRun, setLoadingRun] = useState(false);
  const [briefMode, setBriefMode] = useState<BriefModeKey>(() => {
    if (typeof window === "undefined") return "balanced";
    const saved = window.localStorage.getItem("vector-daily-brief-mode");
    return saved && ["high-signal", "balanced", "deep-dive"].includes(saved) ? (saved as BriefModeKey) : "balanced";
  });
  const [schedule, setSchedule] = useState<ScheduleKey>(() => {
    if (typeof window === "undefined") return "morning";
    const saved = window.localStorage.getItem("vector-daily-brief-schedule");
    return saved && ["morning", "midday", "evening"].includes(saved) ? (saved as ScheduleKey) : "morning";
  });
  const [timezone, setTimezone] = useState<TimezoneKey>(() => {
    if (typeof window === "undefined") return "UTC+00";
    const saved = window.localStorage.getItem("vector-daily-brief-timezone");
    return saved && ["UTC-08", "UTC-05", "UTC+00", "UTC+01", "UTC+05:30", "UTC+09"].includes(saved)
      ? (saved as TimezoneKey)
      : "UTC+00";
  });
  const [alertKeywords, setAlertKeywords] = useState<string[]>(() => {
    if (typeof window === "undefined") return [];
    const saved = window.localStorage.getItem("vector-daily-alert-keywords");
    if (!saved) return [];
    try {
      const parsed = JSON.parse(saved) as string[];
      return Array.isArray(parsed) ? parsed.filter(Boolean) : [];
    } catch {
      return [];
    }
  });
  const [personalizationEnabled, setPersonalizationEnabled] = useState<boolean>(() => {
    if (typeof window === "undefined") return true;
    const saved = window.localStorage.getItem("vector-daily-personalization-enabled");
    return saved === null ? true : saved === "true";
  });
  const [alertInput, setAlertInput] = useState("");

  const syncPreference = async (
    nextMode: BriefModeKey,
    nextSchedule: ScheduleKey,
    nextTimezone: TimezoneKey,
    nextKeywords: string[],
    nextEnabled: boolean,
  ) => {
    try {
      await api.savePreferences({
        digest_mode: nextMode,
        digest_schedule: nextSchedule,
        digest_timezone: nextTimezone,
        alert_keywords: nextKeywords,
        personalization_enabled: nextEnabled,
      });
    } catch {
      // Best-effort sync: local storage keeps the UI responsive even if the API request fails.
    }
  };

  const load = async () => {
    const [h, d, a, i, pipeline, runs] = await Promise.allSettled([
      api.health(),
      api.digests(),
      api.articles({ page_size: "12", page: "1" }),
      api.interests(),
      api.pipelineStatus(),
      api.pipelineRuns(),
    ]);
    if (h.status === "fulfilled") setHealth(h.value);
    if (d.status === "fulfilled") setDigests(d.value);
    if (a.status === "fulfilled") setRecentArticles(a.value.items);
    if (i.status === "fulfilled") setInterests(i.value);
    if (pipeline.status === "fulfilled") setStatus(pipeline.value);
    if (runs.status === "fulfilled" && runs.value.length > 0) setLatestRun(runs.value[0]);
  };

  useEffect(() => { load(); }, []);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-brief-mode", briefMode);
    }
    void syncPreference(briefMode, schedule, timezone, alertKeywords, personalizationEnabled);
  }, [briefMode]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-brief-schedule", schedule);
    }
    void syncPreference(briefMode, schedule, timezone, alertKeywords, personalizationEnabled);
  }, [schedule]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-brief-timezone", timezone);
    }
    void syncPreference(briefMode, schedule, timezone, alertKeywords, personalizationEnabled);
  }, [timezone]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-alert-keywords", JSON.stringify(alertKeywords));
    }
    void syncPreference(briefMode, schedule, timezone, alertKeywords, personalizationEnabled);
  }, [alertKeywords]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-personalization-enabled", String(personalizationEnabled));
    }
    void syncPreference(briefMode, schedule, timezone, alertKeywords, personalizationEnabled);
  }, [personalizationEnabled]);

  useEffect(() => {
    void (async () => {
      try {
        const prefs = await api.preferences();
        const mapMode = prefs.digest_mode as BriefModeKey;
        const mapSchedule = prefs.digest_schedule as ScheduleKey;
        const mapTimezone = prefs.digest_timezone as TimezoneKey;
        if (["high-signal", "balanced", "deep-dive"].includes(mapMode)) setBriefMode(mapMode);
        if (["morning", "midday", "evening"].includes(mapSchedule)) setSchedule(mapSchedule);
        if (["UTC-08", "UTC-05", "UTC+00", "UTC+01", "UTC+05:30", "UTC+09"].includes(mapTimezone)) setTimezone(mapTimezone);
        if (Array.isArray(prefs.alert_keywords) && prefs.alert_keywords.length > 0) {
          setAlertKeywords(prefs.alert_keywords);
        }
        setPersonalizationEnabled(prefs.personalization_enabled ?? true);
      } catch {
        // Ignore server-side preference failures and fall back to local storage values.
      }
    })();
  }, []);

  const modeMeta = BRIEF_MODES.find((mode) => mode.key === briefMode) ?? BRIEF_MODES[1];
  const scheduleMeta = BRIEF_SCHEDULES.find((entry) => entry.key === schedule) ?? BRIEF_SCHEDULES[0];
  const timezoneMeta = TIMEZONES.find((entry) => entry.key === timezone) ?? TIMEZONES[2];
  const deliveryTime = scheduleMeta.time;

  const addInterest = async (event: React.FormEvent) => {
    event.preventDefault();
    const term = newInterest.trim();
    if (!term) return;
    try {
      await api.createInterest({ name: term, keywords: [term], enabled: true });
      setNewInterest("");
      setNotice(`${term} is now part of your briefing.`);
      await load();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not add that interest.");
    }
  };

  const runPipeline = async () => {
    setLoadingRun(true);
    setNotice(null);
    try {
      setStatus(await api.runPipeline());
      setNotice("Scan started. Your briefing will refresh when it completes.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not start the scan.");
    } finally {
      setLoadingRun(false);
    }
  };

  // Build feed cards from real data: digests first, then recent articles, then none
  const feedCards = digests.length > 0
    ? digests.slice(0, 4).map((d) => ({
        tag: d.category?.toUpperCase() || "AI PICK",
        title: d.category ? `${titleCase(d.category)} News Digest` : d.title,
        summary: d.summary || "",
        subtitle: `${d.article_count} ${d.article_count === 1 ? "story" : "stories"}`,
        time: d.created_at ? formatRelativeTime(d.created_at) : "Latest brief",
        url: d.articles[0]?.url,
        digestId: d.id,
      }))
    : recentArticles.length > 0
    ? recentArticles.slice(0, 4).map((a) => ({
        tag: (a.ai_categories?.[0] || "AI PICK").toUpperCase(),
        title: a.title,
        summary: a.ai_summary || a.summary || "",
        subtitle: a.source_name || "Unknown source",
        time: a.published_at ? formatRelativeTime(a.published_at) : "Recent",
        url: a.url,
        digestId: null,
      }))
    : [];

  const activeInterests = interests.filter((interest) => interest.enabled);
  const addAlertKeyword = () => {
    const value = alertInput.trim();
    if (!value) return;
    setAlertKeywords((current) => Array.from(new Set([...current, value])));
    setAlertInput("");
  };

  const removeAlertKeyword = (keyword: string) => {
    setAlertKeywords((current) => current.filter((item) => item !== keyword));
  };

  const previewStories = [
    {
      tag: (alertKeywords[0] || activeInterests[0]?.name || "AI SIGNAL").toUpperCase(),
      title:
        modeMeta.key === "high-signal"
          ? "The 3 stories most likely to move your day"
          : modeMeta.key === "deep-dive"
          ? "The context behind the biggest shifts"
          : "The market and product moves worth your attention",
      summary:
        modeMeta.key === "deep-dive"
          ? `Your alert focus on ${alertKeywords[0] || "AI"} is guiding the deeper read, with context on the decisions and products shaping this cycle.`
          : `A concise briefing that highlights the most important updates around ${alertKeywords[0] || "your strongest interests"}, and what to watch next.`,
    },
    {
      tag: "WATCHLIST",
      title: "Signals to watch in the next window",
      summary: personalizationEnabled
        ? `Momentum and product reaction are clustered around ${alertKeywords.length > 0 ? alertKeywords.join(", ") : "the themes you care about most"}.`
        : "Your feed is still active, but personalization is paused until you re-enable it.",
    },
    {
      tag: "SUMMARY",
      title: "What to keep in mind before lunch",
      summary: `Your ${scheduleMeta.label.toLowerCase()} brief is tuned to surface the strongest shifts without overwhelming the rest of your day.`,
    },
  ];
  const totalFetched = latestRun?.fetched_articles || 0;
  const totalDigests = latestRun?.digests_created || digests.length;

  const signalPulse = [
    {
      label: "Depth",
      value: Math.min(96, 34 + activeInterests.length * 12 + (digests.length > 0 ? 16 : 0)),
      summary: `${activeInterests.length} tracked themes`,
      accent: "#d6ff3f",
    },
    {
      label: "Coverage",
      value: Math.min(95, 35 + (health?.sources_count ?? 0) * 4),
      summary: `${health?.sources_count ?? 0} live sources`,
      accent: "#7dd3fc",
    },
    {
      label: "Momentum",
      value: Math.min(98, 28 + totalDigests * 14 + (latestRun ? 8 : 0)),
      summary: totalDigests > 0 ? `${totalDigests} digests generated` : "Awaiting your first scan",
      accent: "#7dd3fc",
    },
    {
      label: "Timing",
      value: Math.min(92, 52 + (schedule === "morning" ? 18 : schedule === "midday" ? 12 : 8)),
      summary: `${scheduleMeta.label} · ${timezoneMeta.label}`,
      accent: "#86efac",
    },
  ];

  const trendSignals = (() => {
    const categoryCounts = new Map<string, number>();
    recentArticles.forEach((article) => {
      (article.ai_categories || []).forEach((category) => {
        const key = category.trim();
        if (!key) return;
        categoryCounts.set(key, (categoryCounts.get(key) || 0) + 1);
      });
    });

    const items = [...categoryCounts.entries()]
      .map(([label, count]) => ({
        label,
        count,
        intensity: Math.min(100, 25 + count * 18),
        signal: count >= 2 ? "Rising" : "Watch",
      }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 3);

    if (items.length === 0) {
      return [
        { label: "AI agents", count: 1, intensity: 52, signal: "Watch" },
        { label: "Research", count: 1, intensity: 46, signal: "Watch" },
        { label: "Product", count: 1, intensity: 42, signal: "Watch" },
      ];
    }

    return items;
  })();

  const briefDelta = [
    {
      label: "Volume",
      value: `${Math.min(90, 35 + totalFetched / 10)}%`,
      detail: totalFetched > 0 ? `${totalFetched} stories scanned` : "Waiting for the first scan",
      accent: "#d6ff3f",
    },
    {
      label: "Relevance",
      value: `${Math.min(96, 40 + (recentArticles.filter((article) => (article.feedback_score ?? 0) >= 1).length * 12))}%`,
      detail: recentArticles.length > 0 ? "stories matching your preferences" : "No reading feedback yet",
      accent: "#7dd3fc",
    },
    {
      label: "Watchlist",
      value: `${Math.min(8, Math.max(1, activeInterests.length || 1))} key themes`,
      detail: activeInterests.length > 0 ? "topics currently driving the brief" : "Add interests to sharpen the briefing",
      accent: "#7dd3fc",
    },
  ];

  const executiveSnapshot = [
    {
      label: "Top opportunity",
      value: trendSignals[0]?.label || "AI agents",
      detail: "Most likely to accelerate or surprise your attention mix.",
      accent: "#d6ff3f",
    },
    {
      label: "Highest risk",
      value: activeInterests[0]?.name || "Policy shifts",
      detail: "The area most likely to reshape the current signal landscape.",
      accent: "#d6ff3f",
    },
    {
      label: "Decision lens",
      value: modeMeta.label,
      detail: "Your brief is tuned to favor clarity, speed, and context.",
      accent: "#7dd3fc",
    },
  ];

  const weeklyHighlights = [
    {
      title: "Signal spike",
      value: trendSignals[0]?.label || "AI agents",
      detail: "The clearest story cluster in your recent scan has gained momentum and is pulling the brief upward.",
    },
    {
      title: "Reading climate",
      value: modeMeta.label,
      detail: "Your briefing is currently optimized for a concise, high-clarity read that favors action over noise.",
    },
    {
      title: "Watchpoint",
      value: activeInterests[0]?.name || "Policy shifts",
      detail: "The most important category to watch this week because it influences multiple stories in your queue.",
    },
  ];

  const briefingNarrative = [
    {
      title: "The core story",
      text: `${trendSignals[0]?.label || "AI agents"} is currently the clearest signal in your brief, with the strongest momentum across the latest scan.`,
    },
    {
      title: "What matters now",
      text: `${activeInterests[0]?.name ? titleCase(activeInterests[0].name) : "Your top focus area"} is shaping the brief more than any other theme, so the digest is prioritizing the most relevant developments first.`,
    },
    {
      title: "What to watch",
      text: `The strongest opportunity is in ${trendSignals[0]?.label || "AI agents"}, while the broader watchlist remains anchored around ${activeInterests[0]?.name ? titleCase(activeInterests[0].name) : "your topic mix"}.`,
    },
  ];

  const decisionBoard = [
    {
      title: "Action to take",
      value: "Prioritize the top story cluster",
      detail: "Focus on the strongest signal before the next update cycle and keep the rest in the queue.",
    },
    {
      title: "Decision support",
      value: "Use your brief as the first read",
      detail: "This is the fastest way to understand what is moving, why it matters, and which topic needs more depth.",
    },
    {
      title: "Watchlist",
      value: activeInterests[0]?.name ? titleCase(activeInterests[0].name) : "Topic cluster",
      detail: "Keep this area in view because it is currently influencing the strongest signals in the digest.",
    },
  ];

  return (
    <div className="dashboard">
      <header className="dash-top">
        <div>
          <div className="eyebrow">
            <span className="pulse-dot" />
            GOOD {new Date().getHours() < 12 ? "MORNING" : new Date().getHours() < 18 ? "AFTERNOON" : "EVENING"}, NAVIGATOR
          </div>
          <h1>
            {feedCards.length > 0 ? "Your day is " : "Tune your "}
            <em>{feedCards.length > 0 ? "mapped." : "feed."}</em>
          </h1>
          <p>
            {feedCards.length > 0
              ? `${feedCards.length} stories from ${health?.sources_count || 0} live sources.`
              : "Add topics and scan to start receiving AI-curated briefings."}
          </p>
        </div>
        <div className="dash-actions">
          <button className="scan-button" onClick={runPipeline} disabled={loadingRun}>
            {loadingRun ? "Scanning…" : "↻ Scan now"}
          </button>
          <button className="icon-button" aria-label="Refresh dashboard" onClick={load}>
            ↻
          </button>
        </div>
      </header>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          borderColor: "rgba(23,37,52,0.42)",
          background: "linear-gradient(135deg, rgba(245,242,236,0.98), rgba(233,228,220,0.96))",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.5, textTransform: "uppercase", color: "var(--muted)" }}>
              Digest mode
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, marginTop: 6, color: "var(--ink)" }}>
              {modeMeta.label}
            </div>
          </div>
          <div style={{ fontSize: 12, color: "var(--ink)", maxWidth: 420 }}>
            {modeMeta.summary}
          </div>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 16 }}>
          {BRIEF_MODES.map((mode) => (
            <button
              key={mode.key}
              type="button"
              onClick={() => setBriefMode(mode.key)}
              style={{
                border: briefMode === mode.key ? `1px solid ${mode.accent}` : "1px solid rgba(23,37,52,0.2)",
                background: briefMode === mode.key ? "rgba(230,91,49,0.1)" : "rgba(255,255,255,0.2)",
                color: "#172534",
                borderRadius: 999,
                padding: "8px 12px",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {mode.label}
            </button>
          ))}
        </div>
      </section>

      {notice && (
        <div className="notice" role="status">
          {notice}
          <button onClick={() => setNotice(null)}>×</button>
        </div>
      )}

      <section className="dashboard-strip">
        <div>
          <span>YOUR FEED IS TUNED TO</span>
          <div className="interest-pills">
            {activeInterests.slice(0, 5).map((interest) => (
              <b key={interest.id}>{interest.name}</b>
            ))}
            {activeInterests.length === 0 && (
              <b className="muted-pill">Choose your first topic</b>
            )}
            <form onSubmit={addInterest}>
              <input
                aria-label="Add a topic"
                value={newInterest}
                onChange={(e) => setNewInterest(e.target.value)}
                placeholder="Add topic"
              />
              <button type="submit">+ Add topic</button>
            </form>
          </div>
        </div>
        <div className="signal-count">
          <b>{health?.sources_count ?? 0}</b>
          <span>
            live sources
            <br />
            scanning now
          </span>
        </div>
      </section>

      <section className="card" style={{ marginBottom: 20, padding: 18 }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "var(--ink)" }}>
              Personalization
            </div>
            <h3 style={{ margin: "6px 0 0", color: "var(--ink)" }}>Why this briefing matches you</h3>
          </div>
          <button
            type="button"
            onClick={() => setPersonalizationEnabled((value) => !value)}
            style={{
              border: "1px solid rgba(23,37,52,0.2)",
              background: personalizationEnabled ? "rgba(214,255,63,0.18)" : "rgba(15,23,42,0.06)",
              color: "#172534",
              borderRadius: 999,
              padding: "8px 12px",
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            {personalizationEnabled ? "Personalization on" : "Personalization off"}
          </button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 14 }}>
          <div className="card" style={{ padding: 14, background: "rgba(255,255,255,0.24)" }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "var(--ink)" }}>Mode</div>
            <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8, color: "var(--ink)" }}>{modeMeta.label}</div>
          </div>
          <div className="card" style={{ padding: 14, background: "rgba(255,255,255,0.24)" }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "var(--ink)" }}>Focus</div>
            <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8, color: "var(--ink)" }}>{activeInterests.length} active interests</div>
          </div>
          <div className="card" style={{ padding: 14, background: "rgba(255,255,255,0.24)" }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "var(--ink)" }}>Signal</div>
            <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8, color: "var(--ink)" }}>{health?.sources_count ?? 0} live sources</div>
          </div>
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(236,231,223,0.96))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "var(--muted)" }}>
              Alert watchlist
            </div>
            <h3 style={{ margin: "6px 0 0", color: "var(--ink)" }}>Terms that should trigger faster attention</h3>
          </div>
          <div style={{ fontSize: 12, color: "var(--ink)" }}>
            {alertKeywords.length} tracked terms
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 16 }}>
          {alertKeywords.length === 0 ? (
            <div style={{ color: "var(--muted)", fontSize: 13 }}>No watchlist terms yet. Add a keyword to surface items faster.</div>
          ) : (
            alertKeywords.map((keyword) => (
              <span
                key={keyword}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 8,
                  borderRadius: 999,
                  background: "rgba(214,255,63,0.18)",
                  border: "1px solid rgba(23,37,52,0.18)",
                  padding: "8px 10px",
                  color: "#172534",
                  fontSize: 12,
                  fontWeight: 700,
                }}
              >
                {keyword}
                <button type="button" onClick={() => removeAlertKeyword(keyword)} aria-label={`Remove ${keyword}`} style={{ border: "none", background: "transparent", color: "#172534", cursor: "pointer", fontWeight: 800 }}>×</button>
              </span>
            ))
          )}
        </div>

        <div style={{ display: "flex", gap: 8, marginTop: 16, flexWrap: "wrap" }}>
          <input
            value={alertInput}
            onChange={(event) => setAlertInput(event.target.value)}
            placeholder="Track keywords like policy, energy, AI agents"
            style={{ flex: 1, minWidth: 220, borderRadius: 12, border: "1px solid rgba(23,37,52,0.2)", padding: "10px 12px", background: "rgba(255,255,255,0.22)", color: "#172534" }}
          />
          <button type="button" onClick={addAlertKeyword} style={{ border: "1px solid rgba(23,37,52,0.2)", borderRadius: 12, padding: "10px 14px", background: "rgba(230,91,49,0.1)", color: "#172534", fontWeight: 700, cursor: "pointer" }}>
            Add keyword
          </button>
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(191,212,238,0.14))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "var(--muted)" }}>
              Briefing narrative
            </div>
            <h3 style={{ margin: "6px 0 0", color: "var(--ink)" }}>What the digest is saying right now</h3>
          </div>
          <div style={{ color: "var(--ink)", fontSize: 13 }}>
            A story-first read on the current signal landscape.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          {briefingNarrative.map((item) => (
            <div key={item.title} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "var(--muted)" }}>{item.title}</div>
              <p style={{ margin: "10px 0 0", color: "var(--ink)", lineHeight: 1.6, fontSize: 13 }}>{item.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          borderColor: "rgba(23,37,52,0.45)",
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(191,212,238,0.14))",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.5, textTransform: "uppercase", color: "#364a5d" }}>
              Smart schedule
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, marginTop: 6 }}>
              {scheduleMeta.label}
            </div>
          </div>
          <div style={{ fontSize: 12, color: "#172534", maxWidth: 420 }}>
            {scheduleMeta.summary}
          </div>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 16 }}>
          {BRIEF_SCHEDULES.map((entry) => (
            <button
              key={entry.key}
              type="button"
              onClick={() => setSchedule(entry.key)}
              style={{
                border: schedule === entry.key ? `1px solid ${entry.accent}` : "1px solid rgba(148,163,184,0.25)",
                background: schedule === entry.key ? "rgba(230,91,49,0.08)" : "rgba(255,255,255,0.2)",
                color: "#172534",
                borderRadius: 999,
                padding: "8px 12px",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {entry.label} · {entry.time}
            </button>
          ))}
        </div>
      </section>

      <section className="card" style={{ marginBottom: 20, padding: 18 }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Brief preview
            </div>
            <h3 style={{ margin: "6px 0 0" }}>What your next digest will emphasize</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            {scheduleMeta.label} · {scheduleMeta.time}
          </div>
        </div>

        <div style={{ display: "grid", gap: 12, marginTop: 16 }}>
          {previewStories.map((story, index) => (
            <div
              key={story.title}
              style={{
                border: "1px solid rgba(23,37,52,0.15)",
                background: index === 0 ? "rgba(223,233,191,0.14)" : "rgba(255,255,255,0.22)",
                borderRadius: 16,
                padding: 14,
              }}
            >
              <div style={{ fontSize: 10, letterSpacing: 1.3, textTransform: "uppercase", color: "#364a5d" }}>
                {story.tag}
              </div>
              <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8 }}>{story.title}</div>
              <p style={{ margin: "8px 0 0", color: "#172534", lineHeight: 1.5 }}>{story.summary}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(223,233,191,0.14))",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Delivery window
            </div>
            <h3 style={{ margin: "6px 0 0" }}>When your briefing should land</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            {timezoneMeta.label} · {deliveryTime}
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12, marginTop: 16 }}>
          <div style={{ border: "1px solid rgba(23,37,52,0.15)", borderRadius: 16, padding: 14 }}>
            <div style={{ fontSize: 10, letterSpacing: 1.3, textTransform: "uppercase", color: "#364a5d" }}>Time zone</div>
            <div style={{ marginTop: 10, display: "flex", flexWrap: "wrap", gap: 8 }}>
              {TIMEZONES.map((entry) => (
                <button
                  key={entry.key}
                  type="button"
                  onClick={() => setTimezone(entry.key)}
                  style={{
                    border: timezone === entry.key ? "1px solid #7dd3fc" : "1px solid rgba(148,163,184,0.25)",
                    background: timezone === entry.key ? "rgba(230,91,49,0.08)" : "rgba(255,255,255,0.2)",
                    color: "#172534",
                    borderRadius: 999,
                    padding: "7px 10px",
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  {entry.label}
                </button>
              ))}
            </div>
          </div>

          <div style={{ border: "1px solid rgba(23,37,52,0.15)", borderRadius: 16, padding: 14 }}>
            <div style={{ fontSize: 10, letterSpacing: 1.3, textTransform: "uppercase", color: "#364a5d" }}>Quick summary</div>
            <div style={{ fontSize: 18, fontWeight: 700, marginTop: 10 }}>{scheduleMeta.label}</div>
            <p style={{ margin: "8px 0 0", color: "#172534", lineHeight: 1.5 }}>
              Your digest is configured for {scheduleMeta.time} in {timezoneMeta.label}. This keeps the brief aligned to your working rhythm.
            </p>
          </div>
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(191,212,238,0.14))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Signal pulse
            </div>
            <h3 style={{ margin: "6px 0 0" }}>Why this briefing feels tailored</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            Live briefing quality across your attention mix.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {signalPulse.map((metric) => (
            <div key={metric.label} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>
                  {metric.label}
                </div>
                <div style={{ fontSize: 12, fontWeight: 700, color: metric.accent }}>{metric.value.toFixed(0)}%</div>
              </div>
              <div style={{ height: 10, borderRadius: 999, background: "rgba(23,37,52,0.08)", overflow: "hidden", marginTop: 12 }}>
                <div
                  style={{
                    width: `${metric.value}%`,
                    height: "100%",
                    borderRadius: 999,
                    background: `linear-gradient(90deg, ${metric.accent}, rgba(255,255,255,0.8))`,
                  }}
                />
              </div>
              <p style={{ margin: "10px 0 0", color: "#172534", fontSize: 12, lineHeight: 1.5 }}>{metric.summary}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(15,23,42,0.7), rgba(248,113,113,0.08))",
          borderColor: "rgba(252,165,165,0.4)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Trend radar
            </div>
            <h3 style={{ margin: "6px 0 0" }}>What is moving in your world</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            Themes getting more attention in the latest scan.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          {trendSignals.map((item) => (
            <div key={item.label} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.label}</div>
                <div style={{ fontSize: 11, fontWeight: 700, color: "#f8fafc" }}>{item.signal}</div>
              </div>
              <div style={{ fontSize: 25, fontWeight: 800, marginTop: 10 }}>{item.intensity.toFixed(0)}%</div>
              <div style={{ height: 9, borderRadius: 999, background: "rgba(23,37,52,0.08)", overflow: "hidden", marginTop: 12 }}>
                <div
                  style={{
                    width: `${item.intensity}%`,
                    height: "100%",
                    borderRadius: 999,
                    background: "linear-gradient(90deg, rgba(223,233,191,0.95), rgba(125,211,252,0.9), rgba(223,233,191,0.82))",
                  }}
                />
              </div>
              <p style={{ margin: "10px 0 0", color: "#172534", fontSize: 12, lineHeight: 1.5 }}>{item.count} mentions in the latest scan</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(191,212,238,0.14))",
          borderColor: "rgba(23,37,52,0.35)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Brief delta
            </div>
            <h3 style={{ margin: "6px 0 0" }}>What changed since yesterday</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            A quick read on how your signal has shifted.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {briefDelta.map((metric) => (
            <div key={metric.label} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{metric.label}</div>
              <div style={{ fontSize: 24, fontWeight: 800, marginTop: 10, color: metric.accent }}>{metric.value}</div>
              <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 12 }}>{metric.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(223,233,191,0.14))",
          borderColor: "rgba(214,255,63,0.22)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Executive snapshot
            </div>
            <h3 style={{ margin: "6px 0 0" }}>Your briefing in one glance</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            A decision-ready summary of what matters now.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          {executiveSnapshot.map((item) => (
            <div key={item.label} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.label}</div>
              <div style={{ fontSize: 22, fontWeight: 800, marginTop: 10, color: item.accent }}>{item.value}</div>
              <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(191,212,238,0.14))",
          borderColor: "rgba(23,37,52,0.35)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Weekly highlights
            </div>
            <h3 style={{ margin: "6px 0 0" }}>The story arc behind this week's briefing</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            A narrative summary of how your attention is moving.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12, marginTop: 16 }}>
          {weeklyHighlights.map((item) => (
            <div key={item.title} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.title}</div>
              <div style={{ fontSize: 22, fontWeight: 800, marginTop: 10 }}>{item.value}</div>
              <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(223,233,191,0.14))",
          borderColor: "rgba(214,255,63,0.22)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Decision board
            </div>
            <h3 style={{ margin: "6px 0 0" }}>What your briefing is telling you to do next</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            A simple, clear action layer for the next brief window.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          {decisionBoard.map((item) => (
            <div key={item.title} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.title}</div>
              <div style={{ fontSize: 20, fontWeight: 800, marginTop: 10 }}>{item.value}</div>
              <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 20,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(223,233,191,0.14))",
          borderColor: "rgba(214,255,63,0.22)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Quick wins
            </div>
            <h3 style={{ margin: "6px 0 0" }}>The three moves worth making before the next brief lands</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>Low effort, high signal.</div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          <div style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>1 · Confirm the top cluster</div>
            <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 13 }}>
              Keep {trendSignals[0]?.label || "your strongest topic"} visible in the brief so the signal is not diluted by less relevant updates.
            </p>
          </div>
          <div style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>2 · Tune your next scan</div>
            <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 13 }}>
              Use a tighter {modeMeta.label.toLowerCase()} mode to make the next digest more decisive and less noisy.
            </p>
          </div>
          <div style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>3 · Keep the watchlist fresh</div>
            <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 13 }}>
              Refresh your interests so the digest keeps reflecting what matters most instead of stale context.
            </p>
          </div>
        </div>
      </section>

      {activeInterests.length === 0 && (
        <section className="onboarding-card">
          <div>
            <span>FIRST BRIEFING</span>
            <h2>What do you want to keep close?</h2>
            <p>
              Add topics like "AI agents", "robotics", or a company you follow. We'll use them to
              tune your daily brief.
            </p>
            <div className="suggested-interests">
              {["AI agents", "OpenAI", "Robotics", "AI research"].map((term) => (
                <button key={term} type="button" onClick={() => setNewInterest(term)}>
                  + {term}
                </button>
              ))}
            </div>
          </div>
          <form onSubmit={addInterest}>
            <input
              value={newInterest}
              onChange={(e) => setNewInterest(e.target.value)}
              placeholder="Try: AI agents"
            />
            <button className="lime-button">
              Tune my feed <span>↗</span>
            </button>
          </form>
        </section>
      )}

      <div className="feed-head">
        <div>
          <span className="section-kicker">
            {digests.length > 0 ? "TODAY'S BRIEFING" : recentArticles.length > 0 ? "RECENT STORIES" : "YOUR FEED"}
          </span>
          <h2>{digests.length > 0 ? "Worth your attention." : recentArticles.length > 0 ? "From your sources." : "Awaiting first scan."}</h2>
        </div>
        <span className="pipeline-label">
          {status?.status === "running"
            ? "Scan in progress"
            : totalFetched > 0
            ? `${totalFetched} articles · ${totalDigests} digests`
            : "No data yet"}
        </span>
      </div>

      {feedCards.length === 0 && (
        <p className="example-note">
          No stories yet. Add some interests and run your first scan to see AI-curated briefings here.
        </p>
      )}

      <section className="feed-grid">
        {feedCards.map((card, i) => (
          <article className={`signal-card card-${i}`} key={card.title + i}>
            <div className="card-no">0{i + 1}</div>
            <span className="story-tag">{card.tag}</span>
            <h3>{card.title}</h3>
            {card.summary && <p className="signal-summary">{card.summary}</p>}
            <div className="story-footer">
              <span>
                {card.subtitle} · {card.time}
              </span>
              {card.url ? (
                <a href={card.url} target="_blank" rel="noreferrer">
                  {card.digestId ? "Read top story ↗" : "Read story ↗"}
                </a>
              ) : (
                <Link to="/library">Browse library ↗</Link>
              )}
            </div>
          </article>
        ))}
      </section>

      <section className="dashboard-bottom">
        <div className="quiet-card">
          <span>THE QUIET CORNER</span>
          <h3>Less noise, more knowing.</h3>
          <p>
            {activeInterests.length > 0
              ? `${activeInterests.length} interests are currently shaping what you see. ${
                  totalFetched > 0 ? `Last scan found ${totalFetched} articles.` : ""
                }`
              : "Choose a few interests to begin tuning your feed."}
          </p>
        </div>
        <div className="activity">
          <span>DAILY ACTIVITY</span>
          <p>
            <b>{digests.length}</b> live digests currently in your library
          </p>
          <div>
            {Array.from({ length: 7 }).map((_, i) => (
              <i key={i} style={{ height: `${30 + Math.sin(i * 1.2) * 40}%` }} />
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

