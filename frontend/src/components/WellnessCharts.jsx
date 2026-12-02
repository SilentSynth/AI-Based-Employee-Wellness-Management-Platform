"use client";

import { useState } from "react";
const COLORS = ["#f4be42", "#5a8df5", "#ad85d5", "#67bba5", "#eb8687", "#99a5ba", "#75bed3", "#c38aa0"];

export function SentimentTrend({ history = [] }) {
  const points = [...history].filter(row => Number.isFinite(row.vader_scores?.compound))
    .sort((a, b) => new Date(a.created_at) - new Date(b.created_at)).slice(-20);
  const x = i => 48 + (points.length === 1 ? 244 : i / (points.length - 1) * 488);
  const y = value => 126 - value * 95;
  const path = points.map((row, i) => `${i ? "L" : "M"}${x(i)},${y(row.vader_scores.compound)}`).join(" ");
  return <article className="overview-chart">
    <h2>Your emotional rhythm</h2><p>Sentiment of your latest 20 journal entries, oldest to newest.</p>
    {!points.length ? <div className="chart-empty">Your rhythm starts with your first journal entry.</div> : <>
      <svg viewBox="0 0 560 270" role="img" aria-label={`Sentiment trend across ${points.length} journal entries, scores from minus one to one`}>
        <defs><linearGradient id="trend-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#569cb1" stopOpacity=".16"/><stop offset="100%" stopColor="#569cb1" stopOpacity="0"/></linearGradient></defs>
        {[-1, -.5, 0, .5, 1].map(value => <g key={value}><line x1="48" y1={y(value)} x2="536" y2={y(value)} stroke={value === 0 ? "var(--bg-card-border)" : "var(--chart-grid)"} strokeDasharray={value === 0 ? "4 4" : undefined}/><text x="34" y={y(value) + 4} textAnchor="end" fill="var(--text-muted)" fontSize="14">{value.toFixed(1)}</text></g>)}
        {points.length > 1 && <path d={`${path} L${x(points.length - 1)},230 L${x(0)},230 Z`} fill="url(#trend-fill)"/>}
        <path d={path} fill="none" stroke="#418ca6" strokeWidth="2.5" strokeLinejoin="round"/>
        {points.map((row, i) => <g key={row.id}><circle cx={x(i)} cy={y(row.vader_scores.compound)} r="3.5" fill="#418ca6"><title>{new Date(row.created_at).toLocaleString()}: {row.vader_scores.compound.toFixed(3)}</title></circle>{(i === 0 || i === points.length - 1) && <text x={x(i)} y="254" textAnchor="middle" fill="var(--text-muted)" fontSize="14">{new Date(row.created_at).toLocaleDateString(undefined, {month: "short", day: "numeric"})}</text>}</g>)}
      </svg>
      <details className="chart-data"><summary>View chart data</summary><ul>{points.map(row => <li key={row.id}>{new Date(row.created_at).toLocaleString()}: {row.vader_scores.compound.toFixed(3)}</li>)}</ul></details>
    </>}
  </article>;
}

export function EmotionMix({ report, emotionHistory = [], emotionSummary }) {
  const [tab, setTab] = useState("emotion");
  const sentiment = [{label: "Positive", value: report?.positive_count || 0}, {label: "Neutral", value: report?.neutral_count || 0}, {label: "Negative", value: report?.negative_count || 0}];
  const counts = {};
  emotionHistory.forEach(row => (row.prediction?.transformer?.emotions || []).forEach(item => { counts[item.label] = (counts[item.label] || 0) + 1; }));
  const ranked = emotionSummary ? emotionSummary.distribution.map(item => [item.label, item.count]) : Object.entries(counts).sort((a,b) => b[1] - a[1]);
  const emotions = ranked.slice(0, 7).map(([label,value]) => ({label,value}));
  if (ranked.length > 7) emotions.push({label: "Other", value: ranked.slice(7).reduce((sum,item) => sum + item[1], 0)});
  const data = (tab === "sentiment" ? sentiment : emotions).filter(item => item.value > 0);
  const total = data.reduce((sum, item) => sum + item.value, 0);
  let offset = 0;
  return <article className="overview-chart mix-chart">
    <div className="mix-tabs" role="tablist" aria-label="Chart type">{["emotion", "sentiment"].map(value => <button key={value} id={`${value}-tab`} role="tab" aria-selected={tab === value} aria-controls="mix-panel" onClick={() => setTab(value)}>{value === "emotion" ? "Emotion mix" : "Sentiment mix"}</button>)}</div>
    <div role="tabpanel" id="mix-panel" aria-labelledby={`${tab}-tab`}>
      {!total ? <div className="chart-empty">{tab === "emotion" ? "Save a transformer analysis to see your emotion mix. A trained model is required." : "Add a journal entry to see your sentiment mix."}</div> : <>
        <svg viewBox="0 0 260 245" role="img" aria-label={`${tab} distribution: ${data.map(item => `${item.label} ${item.value}`).join(", ")}`}>
          <circle cx="130" cy="116" r="77" fill="none" stroke="var(--surface-soft)" strokeWidth="28"/>
          {data.map((item,i) => { const fraction = item.value / total; const start = offset; offset += fraction; return <circle key={item.label} cx="130" cy="116" r="77" fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth="28" pathLength="100" strokeDasharray={`${fraction * 100} ${100 - fraction * 100}`} strokeDashoffset={-start * 100} transform="rotate(-90 130 116)"><title>{item.label}: {item.value} ({(fraction * 100).toFixed(1)}%)</title></circle>; })}
          <text x="130" y="113" textAnchor="middle" className="donut-total">{total}</text><text x="130" y="135" textAnchor="middle" fill="var(--text-muted)" fontSize="14">{tab === "emotion" ? "label selections" : "entries"}</text>
        </svg>
        <ul className="mix-legend">{data.map((item,i) => <li key={item.label}><span style={{background: COLORS[i % COLORS.length]}}/><span>{item.label}</span><strong>{(item.value / total * 100).toFixed(0)}%</strong></li>)}</ul>
      </>}
      <p className="mix-note">{tab === "emotion" ? "Share of selected labels across all saved mixed analyses. An entry can have several labels." : "Share of journal entries by VADER polarity."}</p>
    </div>
  </article>;
}
