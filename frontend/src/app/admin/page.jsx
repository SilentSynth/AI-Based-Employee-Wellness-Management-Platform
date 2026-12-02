"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, RefreshCw, ShieldCheck } from "lucide-react";
import { apiRequest, getAuthToken } from "../../lib/api";

const number = value => value == null ? "—" : value.toLocaleString();
const percent = value => value == null ? "No data yet" : `${value.toFixed(1)}%`;
const milliseconds = value => value == null ? "—" : `${value.toFixed(1)} ms`;

export default function AdminDashboard() {
  const router = useRouter();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [updated, setUpdated] = useState(null);
  const load = useCallback(async () => {
    setBusy(true); setError("");
    try { setData(await apiRequest("/admin/analytics")); setUpdated(new Date()); }
    catch (err) { setData(null); setError(err.message); }
    finally { setBusy(false); }
  }, []);
  useEffect(() => {
    if (!getAuthToken()) { router.replace("/login"); return; }
    load();
  }, [router, load]);
  const performance = data?.performance;
  const max = Math.max(1, ...(data?.usage || []).map(row => row.count));
  return <main className="admin-dashboard">
    <a className="admin-back" href="/dashboard"><ArrowLeft size={16}/>My dashboard</a>
    <div className="overview-heading"><div><p className="overview-eyebrow"><ShieldCheck size={15}/> Administration</p><h1>Platform analytics</h1><p>Aggregate usage and operational performance.</p></div><button className="admin-refresh" onClick={load} disabled={busy}><RefreshCw size={16}/>{busy ? "Refreshing…" : "Refresh"}</button></div>
    {error && <p className="dashboard-alert error" role="alert">{error}</p>}
    {busy && !data && <p role="status">Loading analytics…</p>}
    {data && <>
      <p className="analytics-updated">Updated {updated?.toLocaleTimeString()} · No journal or written feedback text is shown here.</p>
      <div className="admin-stats">
        {[["Registered users", data.registered_users, "All registered accounts"], ["Active users", data.active_users, "Authenticated activity · last 24h / since restart"], ["Saved analyses", data.saved_analyses, "One per saved journal entry"], ["Recommendations generated", data.recommendations_generated, "Current saved recommendation cards"]].map(([label, value, hint]) => <article key={label}><span>{label}</span><strong>{number(value)}</strong><small>{hint}</small></article>)}
      </div>
      <p className="analytics-scope">{data.totals_scope}</p>
      <div className="admin-two-columns">
        <section className="journal-panel"><h2>Recommendation feedback</h2><div className="admin-rate"><strong>{percent(data.acceptance_rate_percent)}</strong><span>Acceptance rate</span></div><p>Accepted ÷ all generated recommendations × 100. Unanswered cards are included.</p>
          <div className="admin-feedback-breakdown">{[["Accepted", data.accepted, "#55ab94"], ["Not for me", data.rejected, "#e27b83"], ["Awaiting feedback", data.pending, "#9ba9c2"]].map(([label, count, color]) => <div key={label}><span><i style={{ background: color }}/>{label}</span><strong>{number(count)}</strong></div>)}</div>
          <small>Among answered cards: {percent(data.answered_acceptance_rate_percent)} accepted. This is the separate rate shown in personal dashboards.</small>
        </section>
        <section className="journal-panel"><h2>Recommendation usage</h2><p>Saved cards generated each day · last 30 days · UTC</p>
          <div className="admin-usage-chart" role="img" aria-label={`Recommendation usage over 30 days, maximum ${max} cards per day`}>
            {data.usage.map(row => <div key={row.date} className="admin-usage-column" title={`${row.date}: ${row.count} recommendations`}><div style={{ height: `${row.count / max * 100}%` }}><span className="sr-only">{row.date}: {row.count}</span></div></div>)}
          </div><div className="admin-usage-axis"><span>{data.usage[0]?.date}</span><span>{max} maximum per day</span><span>{data.usage.at(-1)?.date}</span></div>
          <details className="chart-data"><summary>View daily usage data</summary><div className="analytics-table-wrap"><table><thead><tr><th>Date (UTC)</th><th>Recommendations</th></tr></thead><tbody>{data.usage.map(row => <tr key={row.date}><th>{row.date}</th><td>{row.count}</td></tr>)}</tbody></table></div></details>
        </section>
      </div>
      <section className="journal-panel admin-performance"><h2>API performance</h2><p>Server response time and errors from actual API traffic.</p>
        <div className="admin-stats">{[["Measured requests", number(performance.requests)], ["Mean response", milliseconds(performance.mean_ms)], ["p95 response", milliseconds(performance.p95_ms)], ["Error rate", percent(performance.error_rate_percent)]].map(([label, value]) => <article key={label}><span>{label}</span><strong>{value}</strong></article>)}</div>
        <p className="analytics-scope">{performance.scope} Recording started {new Date(performance.started_at).toLocaleString()}. Active-user tracking uses the same process and time window. Response times include server processing, excluding browser/network time.</p>
        <p>{performance.errors} errors (HTTP 4xx/5xx), including {performance.server_errors} server errors (5xx). The request fetching this page appears on the next refresh.</p>
        {!performance.requests ? <p className="chart-empty">No API requests have completed in this recording window.</p> : <div className="analytics-table-wrap"><table><caption>API routes · latest observed requests</caption><thead><tr><th>Route</th><th>Requests</th><th>Mean</th><th>p95</th><th>Errors</th><th>Error rate</th></tr></thead><tbody>{performance.routes.map(row => <tr key={row.route}><th>{row.route}</th><td>{number(row.requests)}</td><td>{milliseconds(row.mean_ms)}</td><td>{milliseconds(row.p95_ms)}</td><td>{number(row.errors)}</td><td>{percent(row.error_rate_percent)}</td></tr>)}</tbody></table></div>}
      </section>
    </>}
  </main>;
}
