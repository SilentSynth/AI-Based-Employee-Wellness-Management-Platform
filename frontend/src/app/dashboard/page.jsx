"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LayoutDashboard, Sparkles, BookOpen, UserRound, LogOut, Download, RefreshCw, Heart } from "lucide-react";
import ReflectionAnalyzer from "../../components/ReflectionAnalyzer";
import { SentimentTrend, EmotionMix } from "../../components/WellnessCharts";
import { checkinApi, analyticsApi, getAuthToken, getCurrentUser, removeAuthToken, downloadInsightsExport } from "../../lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [report, setReport] = useState(null);
  const [emotionHistory, setEmotionHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [historyVersion, setHistoryVersion] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [active, setActive] = useState("overview");
  const loadReport = useCallback(async () => {
    setLoading(true);
    try { setReport(await analyticsApi.getEmotionReport()); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => {
    if (!getAuthToken()) { router.replace("/login"); return; }
    setUser(getCurrentUser()); loadReport();
  }, [router, loadReport]);
  const name = user?.name || user?.email?.split("@")[0] || "there";
  const entries = report?.history || [];
  const common = report?.total_submissions ? [["Positive", report.positive_count], ["Neutral", report.neutral_count], ["Negative", report.negative_count]].sort((a,b) => b[1] - a[1]) : [];
  const commonTone = common.length ? (common[0][1] === common[1][1] ? "Mixed" : common[0][0]) : "—";
  const average = report?.average_scores?.compound;
  const download = async () => {
    setDownloading(true); setError("");
    try { await downloadInsightsExport(); } catch(err) { setError(err.message); } finally { setDownloading(false); }
  };
  const navigate = id => { setActive(id); document.getElementById(id)?.scrollIntoView({behavior: "smooth", block: "start"}); };
  return <div className="wellness-dashboard">
    <aside className="wellness-sidebar">
      <a className="wellness-brand" href="/"><span><Heart size={19}/></span>MoodMentor</a>
      <p className="sidebar-eyebrow">Your space</p>
      <nav aria-label="Dashboard navigation">{[["overview", LayoutDashboard, "Overview"], ["analyze", Sparkles, "Analyze text"], ["journal", BookOpen, "My journal"], ["profile", UserRound, "My profile"]].map(([id, Icon, label]) => <button key={id} onClick={() => navigate(id)} aria-current={active === id ? "page" : undefined} className={active === id ? "active" : ""}><Icon size={17}/>{label}</button>)}</nav>
      <div className="sidebar-account"><span>Signed in as <strong>{name}</strong></span><button onClick={() => { removeAuthToken(); router.push("/login"); }}><LogOut size={15}/>Log out</button></div>
      <p className="sidebar-footer">A little space for you.</p>
    </aside>
    <main className="wellness-main">
      <section id="overview">
        <div className="overview-heading"><div><p className="overview-eyebrow">Your overview</p><h1>Welcome, {name} <span aria-hidden="true">👋</span></h1><p>Make space for your thoughts and see how your writing feels.</p></div><div className="overview-actions"><button onClick={loadReport} disabled={loading} aria-label="Refresh charts"><RefreshCw size={17}/></button><button onClick={download} disabled={downloading}><Download size={16}/>{downloading ? "Preparing…" : "Export insights"}</button></div></div>
        {error && <p className="dashboard-alert error" role="alert">{error}</p>}{message && <p className="dashboard-alert success" role="status">{message}</p>}
        <div className="overview-stats" aria-busy={loading}>
          <article><span>Journal entries</span><strong>{loading ? "…" : report?.total_submissions || 0}</strong><small>Your saved reflections</small></article>
          <article><span>Average sentiment</span><strong>{loading ? "…" : report?.total_submissions && Number.isFinite(average) ? `${average >= 0 ? "+" : ""}${average.toFixed(2)}` : "—"}</strong><small>VADER score · −1 to +1</small></article>
          <article><span>Most common tone</span><strong>{loading ? "…" : commonTone}</strong><small>Across your journal entries</small></article>
        </div>
        {loading ? <div className="overview-chart chart-empty" role="status">Gathering your reflections…</div> : <div className="overview-chart-grid"><SentimentTrend history={entries}/><EmotionMix report={report} emotionHistory={emotionHistory}/></div>}
        <p className="overview-footnote">These charts describe language patterns, not mental health. Every day can hold more than one feeling.</p>
      </section>
      <ReflectionAnalyzer onHistoryChange={setEmotionHistory} onSaved={loadReport} historyVersion={historyVersion}/>
      <section id="journal" className="journal-panel"><div className="section-heading"><div><p className="overview-eyebrow">Your words, over time</p><h2>My journal</h2></div><BookOpen size={22}/></div>
        {!entries.length ? <p className="chart-empty">Your first reflection belongs here.</p> : <><div className="journal-list">{entries.slice(0,20).map(row => <details key={row.id}><summary><div><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time><p>{row.raw_text.slice(0,100)}{row.raw_text.length > 100 ? "…" : ""}</p></div><span className={`tone-${row.sentiment_tag.toLowerCase()}`}>{row.sentiment_tag}</span></summary><p className="journal-full-text">{row.raw_text}</p></details>)}</div><button className="delete-history" disabled={busy} onClick={async () => {setBusy(true); setError(""); try {await checkinApi.deleteHistory(); setEmotionHistory([]); setHistoryVersion(version => version + 1); await loadReport(); setMessage("All journal entries deleted.");} catch(err) {setError(err.message);} finally {setBusy(false);} }}>Delete all journal entries</button></>}
      </section>
      <section id="profile" className="profile-panel"><UserRound size={22}/><div><h2>My profile</h2><p>{user?.email || "Your signed-in account"}</p><small>{user?.role?.replaceAll("_", " ") || "Team member"}</small></div></section>
    </main>
  </div>;
}
