"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUpRight, Sparkles, Upload } from "lucide-react";
import { apiRequest } from "../lib/api";
import { RecommendationCards } from "./Recommendations";

const COLORS = { joy: "#e8b637", sadness: "#5c8dea", anger: "#e27b83", fear: "#a184d6", disgust: "#55ab94", optimism: "#ed9954", neutral: "#98a5b9" };
const title = value => value.charAt(0).toUpperCase() + value.slice(1);
const percent = value => `${(value * 100).toFixed(1)}%`;

function EmotionPie({ scores }) {
  const detected = scores.filter(item => item.selected && item.confidence > 0);
  const total = detected.reduce((sum, item) => sum + item.confidence, 0);
  const circumference = 2 * Math.PI * 82;
  let offset = 0;
  return <div className="current-emotion-mix">
    {!detected.length ? <div className="current-mix-empty"><Sparkles size={28}/><h4>No clear emotion detected</h4><p>No score reached the detection threshold. Try adding a little more context.</p></div> : <>
      <svg viewBox="0 0 240 240" role="img" aria-label={`Current emotion mix: ${detected.map(item => `${item.label}, model score ${percent(item.confidence)}`).join("; ")}`}>
        <circle cx="120" cy="120" r="82" fill="none" stroke="var(--chart-grid)" strokeWidth="36"/>
        {detected.map(item => {
          const length = item.confidence / total * circumference;
          const start = offset; offset += length;
          return <circle key={item.label} cx="120" cy="120" r="82" fill="none" stroke={COLORS[item.label] || "#798bd6"} strokeWidth="36" strokeDasharray={`${length} ${circumference - length}`} strokeDashoffset={-start} transform="rotate(-90 120 120)"><title>{title(item.label)}: {percent(item.confidence)} model score</title></circle>;
        })}
        <text x="120" y="117" textAnchor="middle" className="current-mix-total">{detected.length}</text>
        <text x="120" y="141" textAnchor="middle" className="current-mix-label">{detected.length === 1 ? "emotion detected" : "emotions detected"}</text>
      </svg>
      <p className="analysis-chart-note">Slices show relative scores of detected emotions. Emotions can overlap; these are not probabilities that add to 100%.</p>
    </>}
  </div>;
}

function CurrentAnalysis({ result, submitted }) {
  const baseline = result.baseline;
  const compound = baseline.scores.compound;
  const scores = [...(result.transformer?.scores || [])].sort((a, b) => b.confidence - a.confidence);
  const detected = scores.filter(item => item.selected);
  const top = (detected.length ? detected : scores).slice(0, 3);
  const emotionalLabels = detected.filter(item => item.label !== "neutral");
  const negativeLabels = new Set(["sadness", "anger", "fear", "disgust"]);
  const positiveLabels = new Set(["joy", "optimism"]);
  const differingResults = emotionalLabels.length > 0 && (
    (baseline.polarity === "Positive" && emotionalLabels.every(item => negativeLabels.has(item.label))) ||
    (baseline.polarity === "Negative" && emotionalLabels.every(item => positiveLabels.has(item.label)))
  );
  const vaderPanel = (
    <article className="current-tone">
      <div className="current-tone-heading"><h4>VADER sentiment</h4><span className={`tone-${baseline.polarity.toLowerCase()}`}>{baseline.polarity}</span></div>
      <p>VADER estimates sentiment from words and punctuation. It can miss the meaning of a sentence.</p>
      <div className="compound-heading"><span>VADER compound score</span><strong>{compound >= 0 ? "+" : ""}{compound.toFixed(3)}</strong></div>
      <div className="compound-track" role="meter" aria-label="VADER compound sentiment" aria-valuemin={-1} aria-valuemax={1} aria-valuenow={compound}><span style={{ left: `${Math.max(0, Math.min(100, (compound + 1) * 50))}%` }}/></div>
      <div className="compound-labels"><span>Negative −1</span><span>Neutral 0</span><span>Positive +1</span></div>
      <div className="current-sentiment-parts">{[["Positive", "pos"], ["Neutral", "neu"], ["Negative", "neg"]].map(([label, key]) => <div key={key}><span>{label}</span><strong>{percent(baseline.scores[key])}</strong></div>)}</div>
      <p className="analysis-chart-note">These proportions describe VADER’s word scoring. Its Neutral share is separate from the emotion model’s Neutral label.</p>
    </article>
  );
  return <section className="current-analysis" aria-labelledby="current-analysis-title" aria-live="polite">
    <div className="current-analysis-heading"><div><p className="overview-eyebrow">Your latest result</p><h3 id="current-analysis-title">Current analysis</h3></div><span className="analysis-kind">{result.mode === "mixed" ? "Mixed emotions" : "VADER sentiment"}</span></div>
    <blockquote className="analyzed-reflection">{submitted.filename ? `Document: ${submitted.filename}` : submitted.text}</blockquote>
    {result.input_truncated && <p className="analysis-chart-note">This result covers the first 10,000 characters of your document.</p>}
    {result.safety && <aside className="human-support-notice" role="note"><h4>Human support may be helpful</h4><p>{result.safety.message}</p><small>This is an automated wording check, not a clinical assessment. Nobody is automatically contacted.</small></aside>}
    {result.transformer && <div className="emotion-model-summary"><h4>Emotion model result</h4><p>{detected.length ? <>Suggested emotions: <strong>{detected.map(item => title(item.label)).join(", ")}</strong></> : "No emotion reached the model’s detection threshold."}</p></div>}
    {differingResults && <p className="analysis-model-difference" role="note">The emotion model suggests {emotionalLabels.map(item => title(item.label)).join(", ")}, while VADER rates the wording as {baseline.polarity.toLowerCase()}. These are separate model outputs; VADER can miss context.</p>}
    {!result.transformer && vaderPanel}
    {result.model_error && <p className="dashboard-alert error" role="alert">Mixed emotion analysis is unavailable. Your VADER result is shown above; nothing was saved. You can retry with VADER only.</p>}
    {result.transformer && <div className="current-emotion-grid">
      <article><h4>Emotion mix</h4><EmotionPie scores={scores}/></article>
      <article className="top-emotions"><h4>{detected.length ? "Top emotions" : "Strongest signals"}</h4><p>{detected.length ? "Detected emotions, ranked by model score." : "These signals stayed below the detection threshold."}</p>
        <ol>{top.map((item, index) => <li key={item.label}><span className="emotion-rank">{index + 1}</span><span className="emotion-dot" style={{ background: COLORS[item.label] || "#798bd6" }}/><span>{title(item.label)}{!item.selected && <small>Below threshold</small>}{item.evidence && <small className="emotion-evidence">Supported by: “{item.evidence.text}”</small>}</span><strong>{percent(item.confidence)}</strong></li>)}</ol>
        <details className="all-emotion-scores"><summary>View all emotion scores</summary><ul>{scores.map(item => <li key={item.label}><span>{title(item.label)}<small>{item.selected ? "Detected" : "Not detected"}</small>{item.evidence && <small className="emotion-evidence">Whole text: {percent(item.evidence.full_text_score)} · Clause: {percent(item.evidence.clause_score)}</small>}</span><strong>{percent(item.confidence)}</strong></li>)}</ul></details>
      </article>
    </div>}
    {!!result.recommendations?.length && <section className="current-recommendations" aria-label="Suggestions for this entry"><h4>Optional suggestions for you</h4><p>Choose what feels useful, or leave these suggestions aside.</p><RecommendationCards items={result.recommendations}/></section>}
    {result.transformer && <details className="vader-comparison"><summary>Compare with VADER word-based sentiment <span>{baseline.polarity} · {compound >= 0 ? "+" : ""}{compound.toFixed(3)}</span></summary><p>VADER is a separate word-based estimate. The emotion analysis above remains the main result.</p>{vaderPanel}</details>}
    <footer className="current-analysis-footer"><span>{result.saved ? "Saved to your journal." : "This analysis was not saved."}</span>{result.transformer?.inference_strategy === "full_text_with_clause_evidence" && <p>Mixed analysis checks the full text and strongly supported clauses. Additional emotions show the wording that supports them.</p>}<p>{result.transformer ? "Emotion scores are uncalibrated model outputs. " : ""}This analysis describes language, not your mental health.</p></footer>
  </section>;
}

export default function ReflectionAnalyzer({ onHistoryChange, onSaved, historyVersion = 0 }) {
  const [mode, setMode] = useState("vader");
  const [text, setText] = useState("");
  const [save, setSave] = useState(false);
  const [result, setResult] = useState(null);
  const [submitted, setSubmitted] = useState(null);
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState(null);
  const fileRef = useRef(null);
  const refresh = useCallback(async () => {
    const rows = await apiRequest("/emotions/history");
    setHistory(rows); onHistoryChange?.(rows);
  }, [onHistoryChange]);
  useEffect(() => { refresh().catch(e => setError(e.message)); }, [refresh, historyVersion]);
  useEffect(() => {
    if (historyVersion > 0) setResult(previous => previous ? { ...previous, saved: false, recommendations: previous.recommendations?.map(row => ({...row,id:null,feedback_available:false,decision:"pending"})) } : previous);
  }, [historyVersion]);
  useEffect(() => {
    if (mode !== "mixed") return;
    let active = true;
    apiRequest("/emotions/status").then(data => { if (active) setStatus(data); }).catch(() => { if (active) setStatus({ available: false }); });
    return () => { active = false; };
  }, [mode]);
  const perform = async (request, snapshot) => {
    setBusy(true); setError(""); setResult(null); setSubmitted(snapshot);
    try {
      const data = await request(); setResult(data);
      if (data.saved) {
        const updates = await Promise.allSettled([refresh(), onSaved?.()]);
        if (updates.some(update => update.status === "rejected")) setError("Your analysis was saved, but history could not refresh. Please refresh the page.");
      }
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const analyze = event => {
    event.preventDefault(); if (!text.trim()) return;
    perform(() => apiRequest("/analyze", { method: "POST", body: JSON.stringify({ text, mode, save, notice_version: "wellness-v1" }) }), { text });
  };
  const upload = event => {
    const file = event.target.files?.[0]; if (!file) return;
    event.target.value = "";
    if (file.size > 5 * 1024 * 1024) { setError("Choose a document smaller than 5 MB."); return; }
    const body = new FormData(); body.append("file", file); body.append("mode", mode); body.append("save", String(save)); body.append("notice_version", "wellness-v1");
    perform(() => apiRequest("/emotions/upload", { method: "POST", body }), { filename: file.name });
  };
  const remove = async () => {
    setBusy(true); setError("");
    try {
      await apiRequest("/emotions/history", { method: "DELETE" });
      setHistory([]); onHistoryChange?.([]); setResult(previous => previous?.mode === "mixed" ? { ...previous, saved: false, recommendations: previous.recommendations?.map(row => ({...row,id:null,feedback_available:false,decision:"pending"})) } : previous);
      await onSaved?.();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  return <section id="analyze" className="journal-composer reflection-analyzer" aria-labelledby="reflection-title">
    <div className="section-heading"><div><p className="overview-eyebrow">A moment to reflect</p><h2 id="reflection-title">What’s on your mind?</h2></div><Sparkles size={22}/></div>
    <p>Check the overall tone, or explore the different emotions in your words.</p>
    <div className="analysis-mode-picker" role="group" aria-label="Analysis method">{[["vader", "VADER only", "Positive, neutral or negative tone"], ["mixed", "Mixed emotions", "Overall tone and multiple emotions"]].map(([value, label, description]) => <button key={value} type="button" aria-pressed={mode === value} disabled={busy} onClick={() => { setMode(value); setResult(null); setError(""); }}><strong>{label}</strong><span>{description}</span></button>)}</div>
    {mode === "mixed" && <p className="analysis-model-status" role="status">{status ? status.available ? "Emotion model ready. A reflection can express more than one emotion." : "Emotion model unavailable. You can still use VADER only." : "Checking the emotion model…"}</p>}
    <form onSubmit={analyze}>
      <label className="sr-only" htmlFor="journal-text">Your reflection</label><textarea id="journal-text" value={text} disabled={busy} onChange={event => setText(event.target.value)} maxLength={10000} rows={4} required placeholder="Today I felt…"/>
      <div className="analysis-save-choice"><label htmlFor="analysis-history-choice">History</label><select id="analysis-history-choice" value={save ? "save" : "temporary"} disabled={busy} onChange={event => setSave(event.target.value === "save")}><option value="save">Save to my journal</option><option value="temporary">Analyze without saving</option></select></div>
      <p className="processing-notice">By choosing Analyze, you ask MoodMentor to process this text for sentiment and optional suggestions. Choose “Save to my journal” to store your entry, results and feedback privately in your account. You can delete them later. This is not a diagnosis.</p>
      <div className="composer-actions"><input ref={fileRef} type="file" accept=".txt,.csv,.xlsx,.pdf" onChange={upload} hidden/><button type="button" disabled={busy} onClick={() => fileRef.current?.click()}><Upload size={16}/>Analyze a document</button><div className="analysis-submit-actions"><button type="button" disabled={busy || (!text && !result)} onClick={() => { setText(""); setResult(null); setError(""); }}>Clear</button><button className="dashboard-primary" disabled={busy || !text.trim()}>{busy ? "Analyzing…" : save ? "Analyze & save" : "Analyze text"}<ArrowUpRight size={16}/></button></div></div>
    </form>
    <small>TXT, CSV, XLSX or PDF · up to 5 MB. Saved analyses appear in your journal.</small>
    {error && <p className="dashboard-alert error" role="alert">{error}</p>}
    {busy && <p className="analysis-working" role="status">{mode === "mixed" ? "Reading the tone and emotions in your words…" : "Checking the tone of your words…"}</p>}
    {result && <CurrentAnalysis result={result} submitted={submitted}/>}
    {!!history.length && <details className="analysis-history"><summary>Saved mixed emotion analyses ({history.length}{history.length === 20 ? "+" : ""})</summary><ul>{history.map(row => <li key={row.id}><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time><p>{row.text.slice(0, 160)}</p><small>{row.prediction.transformer?.emotions.map(e => title(e.label)).join(", ") || "No emotion above threshold"}</small></li>)}</ul><button type="button" className="delete-history" disabled={busy} onClick={remove}>Delete all saved mixed analyses</button></details>}
  </section>;
}
