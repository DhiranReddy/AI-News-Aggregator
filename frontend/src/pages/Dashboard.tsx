import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatRelativeTime, titleCase } from "../format";
import type { Article, Digest, Health, Interest, PipelineRun, PipelineStatus } from "../types";

type BriefModeKey = "high-signal" | "balanced" | "deep-dive";

const BRIEF_MODES: Array<{ key: BriefModeKey; label: string; summary: string; accent: string }> = [
  // Summaries describe what the pipeline does per mode (AggregationEngine.stories_per_topic).
  { key: "high-signal", label: "High signal", summary: "Fast read: the top 3 stories per topic.", accent: "#d6ff3f" },
  { key: "balanced", label: "Balanced", summary: "The standard number of stories per topic.", accent: "#7dd3fc" },
  { key: "deep-dive", label: "Deep dive", summary: "Twice as many stories per topic.", accent: "#7dd3fc" },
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
    nextKeywords: string[],
    nextEnabled: boolean,
  ) => {
    try {
      await api.savePreferences({
        digest_mode: nextMode,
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
    void syncPreference(briefMode, alertKeywords, personalizationEnabled);
  }, [briefMode]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-alert-keywords", JSON.stringify(alertKeywords));
    }
    void syncPreference(briefMode, alertKeywords, personalizationEnabled);
  }, [alertKeywords]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vector-daily-personalization-enabled", String(personalizationEnabled));
    }
    void syncPreference(briefMode, alertKeywords, personalizationEnabled);
  }, [personalizationEnabled]);

  useEffect(() => {
    void (async () => {
      try {
        const prefs = await api.preferences();
        const mapMode = prefs.digest_mode as BriefModeKey;
        if (["high-signal", "balanced", "deep-dive"].includes(mapMode)) setBriefMode(mapMode);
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

  const totalFetched = latestRun?.fetched_articles || 0;
  const totalDigests = latestRun?.digests_created || digests.length;

  // Real counts only: the most common AI categories among the recent stories.
  // Bars are relative to the top theme; no placeholder themes when there's no data.
  const trendSignals = (() => {
    const categoryCounts = new Map<string, number>();
    recentArticles.forEach((article) => {
      (article.ai_categories || []).forEach((category) => {
        const key = category.trim();
        if (!key) return;
        categoryCounts.set(key, (categoryCounts.get(key) || 0) + 1);
      });
    });

    return [...categoryCounts.entries()]
      .map(([label, count]) => ({ label, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 3);
  })();
  const topTrendCount = trendSignals[0]?.count || 1;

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

      {trendSignals.length > 0 && (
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
            Most common themes across your {recentArticles.length} latest stories.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12, marginTop: 16 }}>
          {trendSignals.map((item) => (
            <div key={item.label} style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.label}</div>
              <div style={{ fontSize: 25, fontWeight: 800, marginTop: 10 }}>{item.count}</div>
              <div style={{ height: 9, borderRadius: 999, background: "rgba(23,37,52,0.08)", overflow: "hidden", marginTop: 12 }}>
                <div
                  style={{
                    width: `${(item.count / topTrendCount) * 100}%`,
                    height: "100%",
                    borderRadius: 999,
                    background: "linear-gradient(90deg, rgba(223,233,191,0.95), rgba(125,211,252,0.9), rgba(223,233,191,0.82))",
                  }}
                />
              </div>
              <p style={{ margin: "10px 0 0", color: "#172534", fontSize: 12, lineHeight: 1.5 }}>{item.count === 1 ? "story" : "stories"} tagged with this theme</p>
            </div>
          ))}
        </div>
      </section>
      )}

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

