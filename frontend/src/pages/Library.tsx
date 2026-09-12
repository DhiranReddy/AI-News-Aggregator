import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { Article, SavedArticle } from "../types";

export default function Library() {
  const [articles, setArticles] = useState<Article[]>([]);
  const [query, setQuery] = useState("");
  const [saved, setSaved] = useState<SavedArticle[]>([]);
  const [showSaved, setShowSaved] = useState(false);
  const [source, setSource] = useState("all");
  const [topic, setTopic] = useState("all");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Record<string, "more" | "less">>({});
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);

  const loadPage = (nextPage: number, replace = false) => {
    setLoading(true);
    api.articles({ page_size: "20", page: String(nextPage) })
      .then((response) => {
        setArticles((current) => (replace ? response.items : [...current, ...response.items]));
        setTotal(response.total);
        setPage(nextPage);
      })
      .catch(() => setError("The library could not reach the server. Try refreshing in a moment."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadPage(1, true);
    api.savedArticles().then(setSaved).catch(() => setError("Your reading list could not be loaded."));
  }, []);

  const libraryArticles = useMemo(
    () => (showSaved ? saved.map((item) => item.article) : articles),
    [articles, saved, showSaved],
  );
  const sources = useMemo(
    () => [...new Set(libraryArticles.map((article) => article.source_name).filter(Boolean))] as string[],
    [libraryArticles],
  );
  const topics = useMemo(
    () => [...new Set(libraryArticles.flatMap((article) => article.ai_categories || []))],
    [libraryArticles],
  );
  const visible = useMemo(
    () =>
      libraryArticles.filter((article) => {
        const text = `${article.title} ${article.source_name || ""} ${article.ai_categories?.join(" ") || ""}`.toLowerCase();
        return (
          text.includes(query.toLowerCase()) &&
          (source === "all" || article.source_name === source) &&
          (topic === "all" || (article.ai_categories || []).includes(topic))
        );
      }),
    [libraryArticles, query, source, topic],
  );

  const toggleSaved = async (id: string) => {
    try {
      const existing = saved.find((item) => item.article.id === id);
      if (existing) {
        await api.removeSavedArticle(id);
        setSaved((current) => current.filter((item) => item.article.id !== id));
      } else {
        const created = await api.saveArticle(id);
        setSaved((current) => [created, ...current]);
      }
    } catch {
      setError("That article could not be added to your reading list. Please try again.");
    }
  };

  const giveFeedback = async (id: string, direction: "more" | "less") => {
    try {
      const updated = await api.articleFeedback(id, direction);
      setArticles((current) => current.map((article) => (article.id === id ? updated : article)));
      setFeedback((current) => ({ ...current, [id]: direction }));
    } catch {
      setError("That feedback could not be saved. Please try again.");
    }
  };

  const getSignalTone = (score?: number) => {
    if ((score ?? 0) >= 3) return "Strong match";
    if ((score ?? 0) >= 1) return "Relevant";
    if ((score ?? 0) <= -3) return "Low signal";
    if ((score ?? 0) <= -1) return "Needs less";
    return "Neutral";
  };

  const isSaved = (id: string) => saved.some((item) => item.article.id === id);

  const openArticle = (article: Article) => setSelectedArticle(article);
  const closeArticle = () => setSelectedArticle(null);

  const averageSignal = articles.length
    ? Math.round((articles.reduce((total, article) => total + (article.feedback_score ?? 0), 0) / articles.length) * 10) / 10
    : 0;
  const positiveSignals = articles.filter((article) => (article.feedback_score ?? 0) > 0).length;
  const readingSpotlight = useMemo(() => {
    const ranked = [...libraryArticles].sort((a, b) => (b.feedback_score ?? 0) - (a.feedback_score ?? 0));
    const lead = ranked[0] ?? null;
    const nextReads = ranked.slice(1, 4);

    return {
      lead,
      nextReads,
      momentum: saved.length >= 3 ? "Rising" : saved.length > 0 ? "Building" : "Warm-up",
      readNow: topics.length > 0 ? `Focus lane: ${topics[0]}` : "Add interests to sharpen the queue",
    };
  }, [libraryArticles, saved.length, topics]);
  const libraryInsights = [
    {
      label: "Signal balance",
      value: `${averageSignal > 0 ? "+" : ""}${averageSignal}`,
      detail: `${positiveSignals} stories trending with your preferences`,
      accent: "#d6ff3f",
    },
    {
      label: "Saved queue",
      value: String(saved.length),
      detail: saved.length > 0 ? "stories earmarked for later" : "nothing saved yet",
      accent: "#7dd3fc",
    },
    {
      label: "Current focus",
      value: `${topics.length || 0}`,
      detail: topics.length > 0 ? "active topic clusters" : "add more interests to sharpen the feed",
      accent: "#7dd3fc",
    },
  ];

  return (
    <div className="library-page">
      <header className="library-head">
        <div>
          <span className="section-kicker">THE BRIEFING LIBRARY</span>
          <h1>
            Find your next <em>good read.</em>
          </h1>
          <p>Everything we've caught, ready when you are.</p>
        </div>
        <div className="library-count">
          <b>{articles.length}</b>
          <span>
            stories
            <br />
            in your library
          </span>
        </div>
      </header>

      <section
        className="card"
        style={{
          marginBottom: 18,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(238,233,225,0.96))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Reading signal
            </div>
            <h3 style={{ margin: "6px 0 0" }}>Why this queue is worth your time</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            Your library is learning from what you save and signal.
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginTop: 16 }}>
          {libraryInsights.map((item) => (
            <div key={item.label} style={{ border: "1px solid rgba(23,37,52,0.18)", background: "rgba(255,255,255,0.18)", borderRadius: 16, padding: 14 }}>
              <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>{item.label}</div>
              <div style={{ fontSize: 26, fontWeight: 800, marginTop: 10, color: item.accent }}>{item.value}</div>
              <p style={{ margin: "8px 0 0", color: "#172534", lineHeight: 1.5, fontSize: 12 }}>{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section
        className="card"
        style={{
          marginBottom: 18,
          padding: 18,
          background: "linear-gradient(135deg, rgba(248,245,240,0.98), rgba(236,231,223,0.96))",
          borderColor: "rgba(23,37,52,0.45)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: 1.4, textTransform: "uppercase", color: "#364a5d" }}>
              Briefing spotlight
            </div>
            <h3 style={{ margin: "6px 0 0" }}>The best next read for your current mood</h3>
          </div>
          <div style={{ color: "#172534", fontSize: 13 }}>
            {readingSpotlight.momentum} · {readingSpotlight.readNow}
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1.3fr 1fr", gap: 16, marginTop: 16 }}>
          <div style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 16 }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>Best match</div>
            {readingSpotlight.lead ? (
              <>
                <div style={{ marginTop: 10, fontSize: 20, fontWeight: 700, lineHeight: 1.3 }}>{readingSpotlight.lead.title}</div>
                <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.6, fontSize: 13 }}>
                  {readingSpotlight.lead.ai_summary || readingSpotlight.lead.summary || "This story aligns closely with your current interests and saved reading patterns."}
                </p>
              </>
            ) : (
              <p style={{ margin: "10px 0 0", color: "#172534", lineHeight: 1.6, fontSize: 13 }}>
                Save or signal more stories to unlock a sharper editorial recommendation.
              </p>
            )}
          </div>

          <div style={{ border: "1px solid rgba(23,37,52,0.15)", background: "rgba(255,255,255,0.22)", borderRadius: 16, padding: 16 }}>
            <div style={{ fontSize: 11, letterSpacing: 1.2, textTransform: "uppercase", color: "#364a5d" }}>Next in line</div>
            <ul style={{ margin: "10px 0 0", paddingLeft: 18, color: "#172534", display: "grid", gap: 10 }}>
              {readingSpotlight.nextReads.length > 0 ? (
                readingSpotlight.nextReads.map((article) => (
                  <li key={article.id} style={{ lineHeight: 1.5 }}>
                    <span style={{ color: "#d6ff3f", fontWeight: 700 }}>{article.feedback_score ?? 0}</span> · {article.title}
                  </li>
                ))
              ) : (
                <li style={{ opacity: 0.8 }}>No strong next reads yet. Add interest signals to personalize the queue.</li>
              )}
            </ul>
          </div>
        </div>
      </section>

      <div className="library-controls">
        <label className="search-box">
          ⌕
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search titles, sources, or topics" />
        </label>
        <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Filter source">
          <option value="all">All sources</option>
          {sources.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select value={topic} onChange={(e) => setTopic(e.target.value)} aria-label="Filter topic">
          <option value="all">All topics</option>
          {topics.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <button className={showSaved ? "saved-filter active" : "saved-filter"} onClick={() => setShowSaved(!showSaved)}>
          ★ Saved <span>{saved.length}</span>
        </button>
      </div>

      {loading && (
        <div className="library-skeletons">
          <i />
          <i />
          <i />
        </div>
      )}
      {error && <div className="library-empty">{error}</div>}
      {!loading && !error && visible.length === 0 && (
        <div className="library-empty">
          {showSaved ? "No saved stories yet. Star an article to keep it here." : "No stories match that search."}
        </div>
      )}

      <section className="library-list">
        {visible.map((article) => (
          <article className="library-item" key={article.id} onClick={() => openArticle(article)}>
            <div className="library-main">
              <div className="library-meta">
                <span>{article.source_name || "AI PICK"}</span>
                {article.published_at && (
                  <time>{new Date(article.published_at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</time>
                )}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                <span
                  style={{
                    display: "inline-flex",
                    borderRadius: 999,
                    background: (article.feedback_score ?? 0) >= 1 ? "rgba(223,233,191,0.18)" : (article.feedback_score ?? 0) <= -1 ? "rgba(255,108,53,0.12)" : "rgba(23,37,52,0.08)",
                    color: "#172534",
                    padding: "4px 8px",
                    fontSize: 10,
                    fontWeight: 700,
                    letterSpacing: ".08em",
                    textTransform: "uppercase",
                  }}
                >
                  {article.feedback_score ?? 0} signal
                </span>
                <span style={{ fontSize: 11, color: "#364a5d" }}>{getSignalTone(article.feedback_score)}</span>
              </div>
              <h2>{article.title}</h2>
              {(article.ai_summary || article.summary) && <p>{article.ai_summary || article.summary}</p>}
              {(article.ai_categories || []).length > 0 && (
                <div className="article-tags">
                  {(article.ai_categories || []).slice(0, 3).map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>
              )}
            </div>
            <div className="library-actions" onClick={(event) => event.stopPropagation()}>
              <button
                className={isSaved(article.id) ? "bookmark active" : "bookmark"}
                onClick={() => toggleSaved(article.id)}
                aria-label="Save article"
              >
                ★
              </button>
              <button
                className="feedback"
                onClick={() => giveFeedback(article.id, "more")}
                style={{
                  fontWeight: feedback[article.id] === "more" ? 700 : 400,
                  color: feedback[article.id] === "more" ? "#d6ff3f" : undefined,
                }}
              >
                More like this
              </button>
              <button
                className="feedback"
                onClick={() => giveFeedback(article.id, "less")}
                style={{
                  fontWeight: feedback[article.id] === "less" ? 700 : 400,
                  color: feedback[article.id] === "less" ? "#ffb199" : undefined,
                }}
              >
                Less
              </button>
              <a href={article.url} target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>
                Read ↗
              </a>
            </div>
          </article>
        ))}
      </section>

      {selectedArticle && (
        <div className="article-modal-backdrop" onClick={closeArticle}>
          <div className="article-modal" onClick={(event) => event.stopPropagation()} role="dialog" aria-modal="true">
            <button className="article-modal-close" onClick={closeArticle} aria-label="Close article summary">
              ×
            </button>

            <div className="article-modal-header">
              <span className="article-modal-badge">{selectedArticle.source_name || "AI PICK"}</span>
              <span className="article-modal-score">{selectedArticle.feedback_score ?? 0} signal</span>
            </div>

            <h3>{selectedArticle.title}</h3>
            <p className="article-modal-meta">
              {selectedArticle.published_at ? new Date(selectedArticle.published_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "Recent"}
              {selectedArticle.author ? ` · ${selectedArticle.author}` : ""}
            </p>

            <div className="article-modal-summary">
              {(selectedArticle.ai_summary || selectedArticle.summary) || "This story is relevant to your briefing and is being surfaced because it matches your current signal profile."}
            </div>

            {(selectedArticle.ai_categories || []).length > 0 && (
              <div className="article-modal-tags">
                {(selectedArticle.ai_categories || []).slice(0, 6).map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </div>
            )}

            <div className="article-modal-actions">
              <button className="btn primary" onClick={() => toggleSaved(selectedArticle.id)}>
                {isSaved(selectedArticle.id) ? "Saved" : "Save article"}
              </button>
              <button className="btn" onClick={() => giveFeedback(selectedArticle.id, "more")}>
                More like this
              </button>
              <a className="btn" href={selectedArticle.url} target="_blank" rel="noreferrer">
                Read full story ↗
              </a>
            </div>
          </div>
        </div>
      )}

      {!showSaved && articles.length < total && (
        <button className="load-more" disabled={loading} onClick={() => loadPage(page + 1)}>
          Load more stories ↓
        </button>
      )}
    </div>
  );
}
