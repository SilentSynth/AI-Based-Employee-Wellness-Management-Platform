"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronDown, FileText, MessageSquare } from "lucide-react";
import { apiRequest } from "../lib/api";
import { RecommendationCards } from "./Recommendations";

const title = text => text.charAt(0).toUpperCase() + text.slice(1);
const words = text => text.trim() ? text.trim().split(/\s+/).length : 0;

function SavedAnalysis({ data }) {
  const scores = data.vader_scores || {};
  const emotions = data.transformer?.emotions || [];
  return <>
    <div className="journal-analysis-heading"><h4>Saved analysis</h4><span>{data.transformer ? "Mixed emotions" : "VADER sentiment"}</span></div>
    <div className="journal-analysis-grid">
      <article className="journal-sentiment"><h5>VADER sentiment</h5><div className="journal-sentiment-value"><span className={`tone-${(data.sentiment || 'neutral').toLowerCase()}`}>{data.sentiment}</span><strong>{Number.isFinite(scores.compound) ? `${scores.compound >= 0 ? "+" : ""}${scores.compound.toFixed(3)}` : "—"}</strong></div><small>Compound score · −1 to +1</small>
        <div className="journal-polarity-bars">{[["Positive", "pos"], ["Neutral", "neu"], ["Negative", "neg"]].map(([label, key]) => <div key={key}><span>{label}</span><span className={`journal-polarity-track journal-polarity-${key}`}><i style={{ width:`${Math.max(0, Math.min(100, (scores[key] || 0) * 100))}%` }}/></span><strong>{Number.isFinite(scores[key]) ? `${(scores[key] * 100).toFixed(1)}%` : "—"}</strong></div>)}</div>
        <p>These are VADER word-scoring proportions, separate from emotion model scores.</p>
      </article>
      <article className="journal-emotions"><h5>Saved emotions</h5>{data.transformer ? <>{emotions.length ? <ul>{emotions.map(item => <li key={item.label}><span>{title(item.label)}</span>{Number.isFinite(item.confidence) && <strong>{(item.confidence * 100).toFixed(1)}%</strong>}</li>)}</ul> : <p>No emotion reached the saved detection threshold.</p>}<p>Model scores can overlap and are not calibrated probabilities.</p></> : <p>No mixed-emotion result was saved for this entry.</p>}</article>
    </div>
    <section className="journal-entry-suggestions" aria-label="Saved suggestions for this journal entry"><h4>Suggestions & your feedback</h4>{data.recommendations?.length ? <RecommendationCards items={data.recommendations}/> : <p>No suggestions were saved with this entry.</p>}</section>
    <p className="journal-saved-note">Original saved results · opening an entry does not run a new analysis.</p>
  </>;
}

export default function JournalEntries({ entries }) {
  const [details, setDetails] = useState({});
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState({});
  const pending = useRef(new Map());
  useEffect(() => () => { for (const controller of pending.current.values()) controller.abort(); }, []);
  useEffect(() => {
    const update = event => setDetails(previous => Object.fromEntries(Object.entries(previous).map(([id, data]) => [id, {...data, recommendations:data.recommendations?.map(row => row.id === event.detail?.id ? event.detail : row)}])));
    window.addEventListener("moodmentor-feedback-updated", update);
    return () => window.removeEventListener("moodmentor-feedback-updated", update);
  }, []);
  const load = async id => {
    if (pending.current.has(id) || details[id]) return;
    const controller = new AbortController(); pending.current.set(id, controller);
    setLoading(previous => ({...previous, [id]:true}));
    setErrors(previous => ({...previous, [id]:""}));
    try {
      const data = await apiRequest(`/history/${encodeURIComponent(id)}`, { signal:controller.signal });
      if (!controller.signal.aborted) setDetails(previous => ({...previous, [id]:data}));
    } catch (err) { if (!controller.signal.aborted) setErrors(previous => ({...previous, [id]:err.message})); }
    finally { pending.current.delete(id); if (!controller.signal.aborted) setLoading(previous => ({...previous, [id]:false})); }
  };
  return <div className="journal-list journal-entry-list">{entries.slice(0,20).map(row => <details className="journal-entry" key={row.id} onToggle={event => { if (event.currentTarget.open) load(row.id); }}>
    <summary>
      <div className="journal-entry-summary"><div className="journal-entry-meta"><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time><span>{words(row.raw_text)} words</span>{row.source_filename && <span><FileText size={12} aria-hidden="true"/>{row.source_filename}</span>}</div><p className="journal-entry-preview">{row.raw_text.slice(0,150)}{row.raw_text.length > 150 ? "…" : ""}</p><span className="journal-entry-toggle-label"><span className="journal-view-details">View saved analysis</span><span className="journal-hide-details">Hide details</span></span></div>
      <div className="journal-entry-summary-end"><span className={`journal-tone-badge tone-${row.sentiment_tag.toLowerCase()}`}>VADER · {row.sentiment_tag}</span><ChevronDown size={18} className="journal-entry-chevron" aria-hidden="true"/></div>
    </summary>
    <div className="journal-entry-content"><div className="journal-reflection-heading"><MessageSquare size={15} aria-hidden="true"/><h4>Your reflection</h4></div><p className="journal-full-text">{row.raw_text}</p>
      <div className="journal-source-info"><span>{words(row.raw_text)} words · {row.raw_text.length} characters</span><span>{row.source_filename ? `Document: ${row.source_filename}` : "Text entry"}</span></div>
      {loading[row.id] && <p className="journal-detail-loading" role="status">Loading saved analysis…</p>}
      {errors[row.id] && <div className="journal-detail-error" role="alert"><p>Could not load the saved analysis. {errors[row.id]}</p><button type="button" onClick={() => load(row.id)}>Retry</button></div>}
      {details[row.id] && <SavedAnalysis data={details[row.id]}/>}
    </div>
  </details>)}</div>;
}
