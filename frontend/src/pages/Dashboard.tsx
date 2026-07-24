import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatRelativeTime, titleCase } from "../format";
import type { Article, Digest, Health, Interest, PipelineRun, PipelineStatus } from "../types";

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
  const totalFetched = latestRun?.fetched_articles || 0;
  const totalDigests = latestRun?.digests_created || digests.length;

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

