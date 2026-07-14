import { useEffect, useState } from "react";
import { api } from "../api";
import type { Digest, Health } from "../types";

export default function Dashboard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [digests, setDigests] = useState<Digest[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [h, d] = await Promise.all([api.health(), api.digests()]);
        setHealth(h);
        setDigests(d);
      } catch (e) {
        setError(String(e));
      }
    })();
  }, []);

  return (
    <div>
      <div className="hero">
        <h1>Your AI News Dashboard</h1>
        <p>Latest curated digests, grouped by the interests that matter to you.</p>
      </div>

      {error && <p className="muted">{error}</p>}

      <div className="status-bar">
        <div className="stat">
          <div className="num">{health?.sources_count ?? "—"}</div>
          <div className="lbl">Sources</div>
        </div>
        <div className="stat">
          <div className="num">{digests.length}</div>
          <div className="lbl">Recent digests</div>
        </div>
        <div className="stat">
          <div className="num">{health?.unhealthy_sources ?? "—"}</div>
          <div className="lbl">Unhealthy sources</div>
        </div>
      </div>

      <div className="page-head">
        <h2>Recent Digests</h2>
      </div>

      {digests.length === 0 ? (
        <div className="empty">No digests yet. Run the pipeline to generate one.</div>
      ) : (
        <div className="grid">
          {digests.map((d) => (
            <div className="card" key={d.id}>
              <h3>{d.title}</h3>
              <div className="meta">
                {d.category} · {d.article_count} articles ·{" "}
                {new Date(d.created_at || "").toLocaleDateString()}
              </div>
              {d.summary && <p>{d.summary}</p>}
              {d.articles.slice(0, 3).map((a) => (
                <div key={a.id} style={{ marginTop: 10 }}>
                  <a className="tag" href={a.url} target="_blank" rel="noreferrer">
                    {a.title}
                  </a>
                </div>
              ))}
              {d.sent_via.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  {d.sent_via.map((c) => (
                    <span className="pill ok" key={c} style={{ marginRight: 6 }}>
                      {c}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}