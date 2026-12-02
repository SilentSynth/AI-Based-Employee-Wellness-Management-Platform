"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LayoutDashboard, Sparkles, BookOpen, UserRound, LogOut, Download, RefreshCw, Heart, PenLine, Activity, AudioLines, ArrowUpRight } from "lucide-react";
import ReflectionAnalyzer from "../../components/ReflectionAnalyzer";
import RecommendationPanel from "../../components/Recommendations";
import EmotionAnalytics from "../../components/EmotionAnalytics";
import DeleteAccount from "../../components/DeleteAccount";
import CalmArtwork from "../../components/CalmArtwork";
import JournalBrowser from "../../components/JournalBrowser";
import { SentimentTrend, EmotionMix } from "../../components/WellnessCharts";
import { checkinApi, analyticsApi, authApi, apiRequest, getAuthToken, getCurrentUser, removeAuthToken, downloadInsightsExport } from "../../lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [report, setReport] = useState(null);
  const [emotionSummary, setEmotionSummary] = useState(null);
  const [emotionHistory, setEmotionHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [historyVersion, setHistoryVersion] = useState(0);
  const [recommendationVersion, setRecommendationVersion] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [active, setActive] = useState("overview");
  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const [baseline, summary] = await Promise.all([analyticsApi.getEmotionReport(), apiRequest("/analytics/dashboard")]);
      setReport(baseline); setEmotionSummary(summary); setError("");
    }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, []);
  const analysisSaved = useCallback(async () => { await loadReport(); setRecommendationVersion(version => version + 1); }, [loadReport]);
  useEffect(() => {
    if (!getAuthToken()) { router.replace("/login"); return; }
    setUser(getCurrentUser()); authApi.getProfile().then(setUser).catch(err => setError(err.message)); loadReport();
  }, [router, loadReport]);
  const name = user?.name || user?.email?.split("@")[0] || "there";
  const accountRole = { admin: "Administrator", employee: "Team member", manager: "Manager", hr_officer: "HR officer" }[user?.role] || "Your account";
  const entries = report?.history || [];
  const common = report?.total_submissions ? [["Positive", report.positive_count], ["Neutral", report.neutral_count], ["Negative", report.negative_count]].sort((a,b) => b[1] - a[1]) : [];
  const commonTone = common.length ? (common[0][1] === common[1][1] ? "Mixed" : common[0][0]) : "—";
  const average = report?.average_scores?.compound;
  const download = async () => {
    setDownloading(true); setError("");
    try { await downloadInsightsExport(); } catch(err) { setError(err.message); } finally { setDownloading(false); }
  };
  const navigate = id => { setActive(id); document.getElementById(id)?.scrollIntoView({behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"}); };
  return <div className="wellness-dashboard">
    <aside className="wellness-sidebar">
      <a className="wellness-brand" href="/"><span><Heart size={19}/></span>MoodMentor</a>
      <p className="sidebar-eyebrow">Your space</p>
      <nav aria-label="Dashboard navigation">{[["overview", LayoutDashboard, "Overview"], ["emotion-trends", LayoutDashboard, "Emotion trends"], ["analyze", Sparkles, "Analyze text"], ["recommendations", Heart, "Suggestions"], ["journal", BookOpen, "My journal"], ["profile", UserRound, "My profile"]].map(([id, Icon, label]) => <button key={id} onClick={() => navigate(id)} aria-current={active === id ? "page" : undefined} className={active === id ? "active" : ""}><Icon size={17}/>{label}</button>)}{user?.role === "admin" && <a className="admin-nav-link" href="/admin">Admin analytics ↗</a>}</nav>
      <div className="sidebar-account">
        <button type="button" className="sidebar-account-profile" onClick={() => navigate("profile")} aria-label={`View profile for ${name}`}>
          <span className="sidebar-account-avatar" aria-hidden="true">{name.charAt(0).toUpperCase()}</span>
          <span className="sidebar-account-details"><strong title={name}>{name}</strong><small>{accountRole}</small></span>
        </button>
        <button type="button" className="sidebar-logout" onClick={() => { removeAuthToken(); router.push("/login"); }}><LogOut size={17} aria-hidden="true"/>Log out</button>
      </div>
    </aside>
    <main className="wellness-main">
      <section id="overview">
        <div className="overview-heading overview-hero">
          <div className="overview-hero-copy"><p className="overview-eyebrow">Your overview</p><h1>Welcome, {name}</h1><p>Make space for your thoughts and see how your writing feels.</p><div className="overview-quick-actions"><button className="reflection-shortcut" onClick={() => { navigate("analyze"); document.getElementById("journal-text")?.focus({ preventScroll:true }); }}><PenLine size={16} aria-hidden="true"/>New reflection<ArrowUpRight size={15} aria-hidden="true"/></button><button onClick={() => navigate("journal")}>View journal</button></div></div>
          <div className="overview-hero-aside"><CalmArtwork/><div className="overview-actions"><button onClick={loadReport} disabled={loading} aria-label="Refresh charts"><RefreshCw size={17}/></button><button onClick={download} disabled={downloading}><Download size={16}/>{downloading ? "Preparing…" : "Export insights"}</button></div></div>
        </div>
        {error && <p className="dashboard-alert error" role="alert">{error}</p>}{message && <p className="dashboard-alert success" role="status">{message}</p>}
        <div className="overview-stats" aria-busy={loading}>
          <article><span className="stat-label"><BookOpen size={17} aria-hidden="true"/>Journal entries</span><strong>{loading ? "…" : report?.total_submissions || 0}</strong><small>Your saved reflections</small></article>
          <article><span className="stat-label"><Activity size={17} aria-hidden="true"/>Average sentiment</span><strong>{loading ? "…" : report?.total_submissions && Number.isFinite(average) ? `${average >= 0 ? "+" : ""}${average.toFixed(2)}` : "—"}</strong><small>VADER score · −1 to +1</small></article>
          <article><span className="stat-label"><AudioLines size={17} aria-hidden="true"/>Most common tone</span><strong>{loading ? "…" : commonTone}</strong><small>Across your journal entries</small></article>
        </div>
        {loading ? <div className="overview-chart chart-empty" role="status">Gathering your reflections…</div> : <div className="overview-chart-grid"><SentimentTrend history={entries}/><EmotionMix report={report} emotionHistory={emotionHistory} emotionSummary={emotionSummary}/></div>}
        <p className="overview-footnote">These charts describe language patterns, not mental health. Every day can hold more than one feeling.</p>
      </section>
      <EmotionAnalytics data={emotionSummary}/>
      <ReflectionAnalyzer onHistoryChange={setEmotionHistory} onSaved={analysisSaved} historyVersion={historyVersion}/>
      <RecommendationPanel refreshVersion={recommendationVersion}/>
      <section id="journal" className="journal-panel"><div className="section-heading"><div><p className="overview-eyebrow">Your words, over time</p><h2>My journal</h2></div><BookOpen size={22}/></div>
        <JournalBrowser refreshVersion={recommendationVersion} hasEntries={!!entries.length} emotions={emotionSummary?.distribution?.map(row=>row.label)||[]} deleting={busy} onDelete={async () => {setBusy(true); setError(""); try {await checkinApi.deleteHistory(); setEmotionHistory([]); setHistoryVersion(version => version + 1); setRecommendationVersion(version => version + 1); await loadReport(); setMessage("All journal entries deleted.");} catch(err) {setError(err.message);} finally {setBusy(false);} }}/>
      </section>
      <section id="profile" className="profile-panel"><UserRound size={22}/><div className="profile-account-details"><h2>My profile</h2><p>{user?.email || "Your signed-in account"}</p><small>{user?.role?.replaceAll("_", " ") || "Team member"}</small><DeleteAccount/></div></section>
    </main>
  </div>;
}
