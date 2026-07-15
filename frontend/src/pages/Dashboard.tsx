import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { Digest, Health, Interest, PipelineStatus } from "../types";

const sample = [
  { tag: "MODEL WATCH", title: "The new generation of open models is making a case for smaller, smarter systems.", source: "The Decoder", time: "12 min ago", url: undefined },
  { tag: "YOUR INTEREST: AGENTS", title: "Why agentic workflows are finally leaving the prototype phase.", source: "MIT Technology Review", time: "34 min ago", url: undefined },
  { tag: "RESEARCH", title: "A practical leap in long-context reasoning arrives from an unexpected place.", source: "Import AI", time: "1 hr ago", url: undefined },
];

export default function Dashboard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [digests, setDigests] = useState<Digest[]>([]);
  const [interests, setInterests] = useState<Interest[]>([]);
  const [newInterest, setNewInterest] = useState("");
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loadingRun, setLoadingRun] = useState(false);

  const load = async () => {
    const [h, d, i, pipeline] = await Promise.allSettled([api.health(), api.digests(), api.interests(), api.pipelineStatus()]);
    if (h.status === "fulfilled") setHealth(h.value);
    if (d.status === "fulfilled") setDigests(d.value);
    if (i.status === "fulfilled") setInterests(i.value);
    if (pipeline.status === "fulfilled") setStatus(pipeline.value);
  };
  useEffect(() => { load(); }, []);
  const addInterest = async (event: React.FormEvent) => {
    event.preventDefault();
    const term = newInterest.trim();
    if (!term) return;
    try { await api.createInterest({ name: term, keywords: [term], enabled: true }); setNewInterest(""); setNotice(`${term} is now part of your signal.`); await load(); }
    catch (error) { setNotice(error instanceof Error ? error.message : "Could not add that interest."); }
  };
  const runPipeline = async () => {
    setLoadingRun(true); setNotice(null);
    try { setStatus(await api.runPipeline()); setNotice("Signal scan started. Your briefing will refresh when it completes."); }
    catch (error) { setNotice(error instanceof Error ? error.message : "Could not start the signal scan."); }
    finally { setLoadingRun(false); }
  };
  const cards = digests.length ? digests.slice(0, 4).map((d) => ({ tag: d.category || "AI SIGNAL", title: d.title, source: `${d.article_count} stories`, time: "Latest brief", url: d.articles[0]?.url })) : sample;
  const activeInterests = interests.filter((interest) => interest.enabled);
  return <div className="dashboard">
    <header className="dash-top"><div><div className="eyebrow"><span className="pulse-dot" /> GOOD MORNING, OPERATOR</div><h1>Your signal is <em>clear.</em></h1><p>A calm read on what is moving through your AI orbit today.</p></div><div className="dash-actions"><button className="scan-button" onClick={runPipeline} disabled={loadingRun}>{loadingRun ? "Scanning…" : "↻ Scan now"}</button><button className="icon-button" aria-label="Refresh dashboard" onClick={load}>↻</button></div></header>
    {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice(null)}>×</button></div>}
    <section className="dashboard-strip"><div><span>YOUR FEED IS TUNED TO</span><div className="interest-pills">{activeInterests.slice(0, 4).map((interest) => <b key={interest.id}>{interest.name}</b>)}{activeInterests.length === 0 && <b className="muted-pill">Choose your first signal</b>}<form onSubmit={addInterest}><input aria-label="Add a topic" value={newInterest} onChange={(e) => setNewInterest(e.target.value)} placeholder="Add topic" /><button type="submit">+ Add signal</button></form></div></div><div className="signal-count"><b>{health?.sources_count ?? 18}</b><span>live sources<br />scanning now</span></div></section>
    {activeInterests.length === 0 && <section className="onboarding-card"><div><span>FIRST TRANSMISSION</span><h2>What do you want to keep close?</h2><p>Add topics like “AI agents”, “robotics”, or a company you follow. We’ll use them to tune your daily brief.</p><div className="suggested-interests">{["AI agents", "OpenAI", "Robotics", "AI research"].map((term) => <button key={term} type="button" onClick={() => setNewInterest(term)}>+ {term}</button>)}</div></div><form onSubmit={addInterest}><input value={newInterest} onChange={(e) => setNewInterest(e.target.value)} placeholder="Try: AI agents" /><button className="lime-button">Tune my feed <span>↗</span></button></form></section>}
    <div className="feed-head"><div><span className="section-kicker">TODAY'S TRANSMISSIONS</span><h2>Worth your attention.</h2></div><span className="pipeline-label">{status?.status === "running" ? "Signal scan in progress" : "Newest signals first"}</span></div>
    {!digests.length && <p className="example-note">Example signals shown until your first scan creates a live briefing.</p>}
    <section className="feed-grid">{cards.map((card, i) => <article className={`signal-card card-${i}`} key={card.title}><div className="card-no">0{i + 1}</div><span className="story-tag">{card.tag}</span><h3>{card.title}</h3><div className="story-footer"><span>{card.source} · {card.time}</span>{card.url ? <a href={card.url} target="_blank" rel="noreferrer">Read signal ↗</a> : <Link to="/library">Browse signals ↗</Link>}</div></article>)}</section>
    <section className="dashboard-bottom"><div className="quiet-card"><span>THE QUIET CORNER</span><h3>Less noise, more knowing.</h3><p>{activeInterests.length ? `${activeInterests.length} interests are currently shaping what you see.` : "Choose a few interests to begin tuning your signal."}</p></div><div className="activity"><span>STATION ACTIVITY</span><p><b>{digests.length}</b> live digests currently in your station</p><div><i /><i /><i /><i /><i /><i /><i /></div></div></section>
  </div>;
}
