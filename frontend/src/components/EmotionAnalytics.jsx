"use client";

import { useState } from "react";

export const EMOTION_COLORS = { joy: "#e6ae25", sadness: "#5a8df5", anger: "#e07881", fear: "#ad85d5", disgust: "#67bba5", optimism: "#39a1bb", neutral: "#99a5ba" };
const title = value => value.charAt(0).toUpperCase() + value.slice(1);

export default function EmotionAnalytics({ data }) {
  const [frequency, setFrequency] = useState("weekly");
  const [selected, setSelected] = useState("all");
  const distribution = data?.distribution || [];
  const periods = data?.trends?.[frequency] || [];
  const labels = distribution.map(item => item.label);
  const visible = selected === "all" ? labels : labels.filter(label => label === selected);
  const max = Math.max(1, ...periods.map(period => Math.max(0, ...visible.map(label => period.counts[label] || 0))));
  const format = value => new Date(`${value}T00:00:00Z`).toLocaleDateString(undefined, { month: "short", ...(frequency === "weekly" ? { day: "numeric" } : { year: "2-digit" }), timeZone: "UTC" });
  return <section id="emotion-trends" className="journal-panel emotion-analytics">
    <div className="section-heading"><div><p className="overview-eyebrow">Your patterns</p><h2>Emotion summary & trends</h2><p>All saved mixed analyses · {data?.total_analyses || 0} entries · UTC periods</p></div></div>
    {!distribution.length ? <p className="chart-empty">Save a mixed-emotion analysis to start your emotion summary and trends. VADER-only entries appear in sentiment charts.</p> : <>
      <div className="emotion-summary-cards">{data.top_emotions.map((item, index) => <article key={item.label}>
        <small>{index === 0 ? "Most frequent emotion" : `#${index + 1} most frequent`}</small><strong><i style={{ background: EMOTION_COLORS[item.label] || "#99a5ba" }}/>{title(item.label)}</strong><span>{item.count} entries · {item.entry_percent.toFixed(1)}% of mixed entries</span>
      </article>)}</div>
      <div className="analytics-controls"><div className="mix-tabs" role="group" aria-label="Emotion trend period">{["weekly", "monthly"].map(value => <button key={value} aria-pressed={frequency === value} onClick={() => setFrequency(value)}>{title(value)}</button>)}</div><label>Emotion <select value={selected} onChange={event => setSelected(event.target.value)}><option value="all">All emotions</option>{labels.map(label => <option key={label} value={label}>{title(label)}</option>)}</select></label></div>
      <p>Emotion occurrences across the latest 12 {frequency === "weekly" ? "weeks (Monday–Sunday)" : "months"}. An entry can include several emotions.</p>
      <div className="emotion-trend-scroll" tabIndex={0} role="region" aria-label="Emotion trend chart"><svg className="emotion-trend-svg" viewBox="0 0 800 280" role="img" aria-label={`${title(frequency)} emotion counts across 12 periods; exact values are available below`}>
        {[0, .5, 1].map(part => <g key={part}><line x1="48" x2="774" y1={230 - part * 198} y2={230 - part * 198} stroke="var(--chart-grid)"/><text x="36" y={235 - part * 198} textAnchor="end" fill="var(--text-muted)" fontSize="13">{(part * max).toFixed(part === .5 && max % 2 ? 1 : 0)}</text></g>)}
        {visible.map(label => <g key={label}><polyline fill="none" stroke={EMOTION_COLORS[label] || "#99a5ba"} strokeWidth="2.5" points={periods.map((period, i) => `${48 + i * 66},${230 - (period.counts[label] || 0) / max * 198}`).join(" ")}/>{periods.map((period, i) => <circle key={period.period} cx={48 + i * 66} cy={230 - (period.counts[label] || 0) / max * 198} r="3" fill={EMOTION_COLORS[label] || "#99a5ba"}><title>{format(period.period)}: {title(label)} {period.counts[label] || 0}</title></circle>)}</g>)}
        {periods.map((period, i) => i % 2 === 0 || i === 11 ? <text key={period.period} x={48 + i * 66} y="260" textAnchor="middle" fill="var(--text-muted)" fontSize="13">{format(period.period)}</text> : null)}
      </svg></div><small className="emotion-trend-scroll-hint">Scroll the chart to explore the full timeline.</small>
      <ul className="analytics-legend">{visible.map(label => <li key={label}><i style={{ background: EMOTION_COLORS[label] || "#99a5ba" }}/>{title(label)}</li>)}</ul>
      <details className="chart-data"><summary>View emotion counts by period</summary><div className="analytics-table-wrap"><table><caption>{title(frequency)} periods start on the dates below (UTC)</caption><thead><tr><th>Period starting</th><th>Mixed entries</th>{visible.map(label => <th key={label}>{title(label)}</th>)}</tr></thead><tbody>{periods.map(period => <tr key={period.period}><th>{period.period}</th><td>{period.entries}</td>{visible.map(label => <td key={label}>{period.counts[label] || 0}</td>)}</tr>)}</tbody></table></div></details>
    </>}
  </section>;
}
