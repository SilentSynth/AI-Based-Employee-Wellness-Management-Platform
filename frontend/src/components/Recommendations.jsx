"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { apiRequest } from "../lib/api";

function WrittenFeedback({ row, busy, onSave }) {
  const id = useId();
  const [draft, setDraft] = useState(row.feedback_comment || "");
  useEffect(() => { setDraft(row.feedback_comment || ""); }, [row.id, row.feedback_comment]);
  if (!row.feedback_available) return null;
  const unchanged = draft.trim() === (row.feedback_comment || "");
  return <details className="recommendation-written-feedback">
    <summary>{row.feedback_comment ? "Edit written feedback" : "Add written feedback"}{row.feedback_comment && <span>Saved</span>}</summary>
    <form onSubmit={event => { event.preventDefault(); onSave(row, draft); }}>
      <label htmlFor={id}>What worked for you, or what could be better?</label>
      <textarea id={id} rows={3} maxLength={1000} value={draft} disabled={busy} onChange={event => setDraft(event.target.value)} placeholder="Optional: tell us what you thought of this suggestion…"/>
      <div className="recommendation-feedback-hint"><small>Private to your account.</small><small>{draft.length}/1000</small></div>
      <div className="recommendation-comment-actions"><button type="submit" disabled={busy || unchanged}>{busy ? "Saving…" : "Save feedback"}</button>{row.feedback_comment && <button type="button" disabled={busy} onClick={() => onSave(row, "")}>Clear feedback</button>}</div>
    </form>
  </details>;
}

export function RecommendationCards({ items = [] }) {
  const [rows, setRows] = useState(items);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { setRows(items); }, [items]);
  useEffect(() => {
    const update = event => setRows(previous => previous.map(row => row.id && row.id === event.detail?.id ? event.detail : row));
    window.addEventListener("moodmentor-feedback-updated", update);
    return () => window.removeEventListener("moodmentor-feedback-updated", update);
  }, []);
  const updateCard = async (row, endpoint, payload, success) => {
    setBusy(row.id); setError(""); setMessage("");
    try {
      const updated = await apiRequest(`/recommendations/${encodeURIComponent(row.id)}/${endpoint}`, { method: "POST", body: JSON.stringify(payload) });
      setRows(previous => previous.map(item => item.id === row.id ? updated : item));
      window.dispatchEvent(new CustomEvent("moodmentor-feedback-updated", { detail: updated }));
      setMessage(success);
    } catch (e) { setError(e.message); }
    finally { setBusy(null); }
  };
  const decide = (row, decision) => {
    const nextDecision = row.decision === decision ? "pending" : decision;
    return updateCard(row, "feedback", { decision: nextDecision }, nextDecision === "pending" ? "Your selection was cleared." : "Your feedback was saved. Click your selected option again to clear it.");
  };
  const saveComment = (row, comment) => updateCard(row, "comment", { comment }, comment.trim() ? "Your written feedback was saved." : "Your written feedback was cleared.");
  if (!rows.length) return null;
  return <div className="recommendation-feedback"><div className="recommendation-cards">
    {rows.map(row => <article className="recommendation-card" key={row.id || row.catalog_key}>
      <div className="recommendation-card-heading"><h4>{row.title}</h4>{row.decision !== "pending" && <span className={`feedback-status ${row.decision}`}>{row.decision === "accepted" ? "Accepted" : "Not for me"}</span>}</div>
      <p>{row.body}</p><small>{row.reason}</small>
      <div className="recommendation-actions"><button type="button" disabled={!!busy || !row.feedback_available} aria-pressed={row.decision === "accepted"} onClick={() => decide(row, "accepted")}>{busy === row.id && busy ? "Saving…" : "Accept suggestion"}</button><button type="button" disabled={!!busy || !row.feedback_available} aria-pressed={row.decision === "rejected"} onClick={() => decide(row, "rejected")}>Not for me</button></div>
      <WrittenFeedback row={row} busy={!!busy} onSave={saveComment}/>
      {!row.feedback_available && <small className="feedback-save-hint">Save an analysis to your journal to record feedback. This preview is not stored.</small>}
    </article>)}
    </div>
    {error && <p className="dashboard-alert error" role="alert">{error}</p>}{message && <p className="feedback-message" role="status">{message}</p>}
  </div>;
}

function FeedbackSummary({ stats }) {
  const total = stats.issued;
  let offset = 0;
  const groups = [
    {label:"Accepted",count:stats.accepted,color:"#55ab94"},
    {label:"Not for me",count:stats.rejected,color:"#e27b83"},
    {label:"Awaiting feedback",count:stats.pending,color:"#9ba9c2"},
  ].map(group => {
    const share = total ? group.count / total * 100 : 0;
    const segment = {...group,share,offset};
    offset += share;
    return segment;
  });
  return <div className="feedback-summary" aria-labelledby="feedback-summary-title">
    <h3 id="feedback-summary-title">All suggestions</h3>
    <p>Your feedback across all saved suggestions.</p>
    <div className="feedback-summary-body">
      <div className="feedback-summary-donut">
        <svg viewBox="0 0 160 160" role="img" aria-label={`${total} saved suggestions: ${stats.accepted} accepted, ${stats.rejected} not for me, ${stats.pending} awaiting feedback`}>
          <circle cx="80" cy="80" r="64" fill="none" stroke="var(--bg-card-border)" strokeWidth="16"/>
          {groups.filter(group => group.count > 0).map(group => <circle key={group.label} cx="80" cy="80" r="64" fill="none" stroke={group.color} strokeWidth="16" pathLength="100" strokeDasharray={`${group.share} ${100 - group.share}`} strokeDashoffset={-group.offset} transform="rotate(-90 80 80)"/>)}
        </svg>
        <div aria-hidden="true"><strong>{total}</strong><span>saved</span></div>
      </div>
      <ul className="feedback-summary-legend">{groups.map(group => <li key={group.label}><i style={{background:group.color}} aria-hidden="true"/><span>{group.label}<small>{total ? `${group.share.toFixed(1)}%` : "—"}</small></span><strong>{group.count}</strong></li>)}</ul>
    </div>
    <small>{total ? "Includes unanswered suggestions. Shares use all saved suggestions." : "Save an analysis to start your feedback overview."}</small>
  </div>;
}

export default function RecommendationPanel({ refreshVersion = 0 }) {
  const [stats, setStats] = useState(null);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      const [analytics, rows] = await Promise.all([apiRequest("/recommendations/analytics"), apiRequest("/recommendations/history")]);
      setStats(analytics); setHistory(rows); setError("");
    } catch (e) { setError(e.message); }
  }, []);
  useEffect(() => { load(); }, [load, refreshVersion]);
  useEffect(() => { window.addEventListener("moodmentor-feedback-updated", load); return () => window.removeEventListener("moodmentor-feedback-updated", load); }, [load]);
  const days = (stats?.daily || []).slice(-7);
  const maximum = Math.max(2, Math.ceil(Math.max(0, ...days.map(day => day.accepted + day.rejected)) / 2) * 2);
  const recentDecisions = days.reduce((total, day) => total + day.accepted + day.rejected, 0);
  return <section id="recommendations" className="journal-panel recommendation-panel" aria-labelledby="suggestion-feedback-title">
    <p className="overview-eyebrow">What works for you</p><h2 id="suggestion-feedback-title">Suggestions & feedback</h2>
    <p>Your choices help you keep track of suggestions you found relevant. Accepting a card does not mean you completed it.</p>
    {error && <p className="dashboard-alert error" role="alert">{error} <button type="button" onClick={load}>Retry</button></p>}
    {stats && <><div className="feedback-stats">{[["Saved suggestions", stats.issued], ["Accepted", stats.accepted], ["Not for me", stats.rejected], ["Awaiting feedback", stats.pending]].map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      <p className="feedback-acceptance">Your acceptance rate: <strong>{stats.acceptance_rate === null ? "No decisions yet" : `${(stats.acceptance_rate * 100).toFixed(1)}%`}</strong></p>
      <small>Accepted ÷ (accepted + rejected). Unanswered cards are excluded.</small>
      <div className="feedback-chart-grid">
      {!!days.length ? <div className="feedback-trend">
        <div className="feedback-trend-heading"><div><h3>Recent feedback</h3><p>Current choices by date · latest {days.length} {days.length === 1 ? "date" : "dates"}</p></div><span className="feedback-trend-total">{recentDecisions} {recentDecisions === 1 ? "response" : "responses"}</span></div>
        <div className="feedback-trend-legend"><span><i className="feedback-color-accepted" aria-hidden="true"/>Accepted</span><span><i className="feedback-color-rejected" aria-hidden="true"/>Not for me</span></div>
        <div className="feedback-trend-scale" aria-hidden="true"><span>0</span><span>{maximum / 2}</span><span>{maximum}</span></div>
        <ul className="feedback-trend-rows" aria-label="Feedback counts by date">
          {days.map(day => <li key={day.date}>
            <time dateTime={day.date} title={new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, {year:"numeric",month:"long",day:"numeric"})}>{new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, {month:"short",day:"numeric"})}</time>
            <div className="feedback-trend-track" role="img" aria-label={`${day.date}: ${day.accepted} accepted, ${day.rejected} not for me`}>
              <div className="feedback-trend-bar" style={{width:`${(day.accepted + day.rejected) / maximum * 100}%`}}>
                {!!day.accepted && <span className="feedback-color-accepted" style={{flex:day.accepted}}/>}
                {!!day.rejected && <span className="feedback-color-rejected" style={{flex:day.rejected}}/>}
              </div>
            </div>
            <strong aria-label={`${day.accepted + day.rejected} total responses`}>{day.accepted + day.rejected}</strong>
          </li>)}
        </ul>
      </div> : <div className="feedback-trend feedback-trend-empty"><h3>Recent feedback</h3><p>Choose “Accept suggestion” or “Not for me” on a saved suggestion to start your trend.</p></div>}
      <FeedbackSummary stats={stats}/>
      </div>
    </>}
    {history.length ? <details className="recommendation-history"><summary>Recent saved suggestions ({history.length})</summary><RecommendationCards items={history}/></details> : <p className="recommendation-empty">Saved suggestions will appear here after you save an analysis.</p>}
  </section>;
}
