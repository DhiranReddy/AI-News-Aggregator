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

  const loadPage = (nextPage: number, replace = false) => {
    setLoading(true);
    api.articles({ page_size: "20", page: String(nextPage) })
      .then((response) => {
        setArticles((current) => (replace ? response.items : [...current, ...response.items]));
        setTotal(response.total);
        setPage(nextPage);
      })
      .catch(() => setError("The library could not reach the signal station. Try refreshing in a moment."))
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
    } catch {
      setError("That feedback could not be saved. Please try again.");
    }
  };

  const isSaved = (id: string) => saved.some((item) => item.article.id === id);

  return (
    <div className="library-page">
      <header className="library-head">
        <div>
          <span className="section-kicker">THE SIGNAL LIBRARY</span>
          <h1>
            Find your next <em>good read.</em>
          </h1>
          <p>Everything the station has caught, ready when you are.</p>
        </div>
        <div className="library-count">
          <b>{articles.length}</b>
          <span>
            signals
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
          {showSaved ? "No saved signals yet. Star an article to keep it here." : "No signals match that search."}
        </div>
      )}

      <section className="library-list">
        {visible.map((article) => (
          <article className="library-item" key={article.id}>
            <div className="library-main">
              <div className="library-meta">
                <span>{article.source_name || "AI SIGNAL"}</span>
                {article.published_at && (
                  <time>{new Date(article.published_at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</time>
                )}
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
            <div className="library-actions">
              <button
                className={isSaved(article.id) ? "bookmark active" : "bookmark"}
                onClick={() => toggleSaved(article.id)}
                aria-label="Save article"
              >
                ★
              </button>
              <button className="feedback" onClick={() => giveFeedback(article.id, "more")}>
                More like this
              </button>
              <button className="feedback" onClick={() => giveFeedback(article.id, "less")}>
                Less
              </button>
              <a href={article.url} target="_blank" rel="noreferrer">
                Read ↗
              </a>
            </div>
          </article>
        ))}
      </section>

      {!showSaved && articles.length < total && (
        <button className="load-more" disabled={loading} onClick={() => loadPage(page + 1)}>
          Load more signals ↓
        </button>
      )}
    </div>
  );
}
