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
              {/* Only once you've rated it: the raw score and a label for the
                  same thing side by side read like two different numbers. */}
              {(article.feedback_score ?? 0) !== 0 && (
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                  <span
                    style={{
                      display: "inline-flex",
                      borderRadius: 999,
                      background: (article.feedback_score ?? 0) >= 1 ? "rgba(223,233,191,0.45)" : "rgba(255,108,53,0.12)",
                      color: "#172534",
                      padding: "4px 8px",
                      fontSize: 11,
                    }}
                  >
                    {getSignalTone(article.feedback_score)}
                  </span>
                </div>
              )}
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
                  color: feedback[article.id] === "more" ? "#e6592b" : undefined,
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
