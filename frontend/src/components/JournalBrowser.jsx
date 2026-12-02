"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Search, Download, ChevronLeft, ChevronRight } from "lucide-react";
import { apiRequest, downloadJournalExport } from "../lib/api";
import JournalEntries from "./JournalEntries";

const EMPTY = {search:"", sentiment:"", emotion:"", date_from:"", date_to:""};
const payload = values => Object.fromEntries(Object.entries(values).map(([key,value]) => [key, value || (key === "search" ? "" : null)]));

export default function JournalBrowser({ refreshVersion, hasEntries, onDelete, deleting, emotions = [] }) {
  const [filters, setFilters] = useState({...EMPTY});
  const [result, setResult] = useState({entries:[],total:0,offset:0,limit:10});
  const [busy, setBusy] = useState(true);
  const [exporting, setExporting] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const applied = useRef({...EMPTY});
  const requestId = useRef(0);
  const load = useCallback(async (values, offset=0) => {
    const id = ++requestId.current;
    setBusy(true); setError(""); setMessage("");
    try {
      const data = await apiRequest('/journal/search', {method:"POST",body:JSON.stringify({...payload(values),offset,limit:10})});
      if (id === requestId.current) {setResult(data);applied.current={...values};}
    } catch (err) {if (id === requestId.current) setError(err.message);}
    finally {if (id === requestId.current) setBusy(false);}
  }, []);
  useEffect(() => {load(applied.current,0);}, [load,refreshVersion]);
  useEffect(() => () => {requestId.current++;}, []);
  const update = event => setFilters(previous => ({...previous,[event.target.name]:event.target.value}));
  const exportRows = async format => {
    setExporting(format);setError("");setMessage("");
    try {await downloadJournalExport(payload(applied.current),format);setMessage(`${format.toUpperCase()} export downloaded.`);}
    catch (err) {setError(err.message);}
    finally {setExporting("");}
  };
  const labels = [...new Set(['joy','sadness','anger','fear','disgust','optimism','neutral',...emotions])];
  return <div className="journal-browser">
    <form className="journal-filter-form" onSubmit={event=>{event.preventDefault();load(filters,0);}}>
      <label className="journal-search-field"><span>Search your journal</span><div><Search size={16} aria-hidden="true"/><input name="search" aria-label="Search journal entries" value={filters.search} onChange={update} maxLength={200} placeholder="Search your reflections…"/></div></label>
      <label>Sentiment<select aria-label="Sentiment" name="sentiment" value={filters.sentiment} onChange={update}><option value="">All sentiments</option>{['Positive','Neutral','Negative'].map(value=><option key={value}>{value}</option>)}</select></label>
      <label>Emotion<select aria-label="Emotion" name="emotion" value={filters.emotion} onChange={update}><option value="">All emotions</option>{labels.map(label=><option value={label} key={label}>{label.charAt(0).toUpperCase()+label.slice(1)}</option>)}</select></label>
      <label>From (UTC)<input name="date_from" type="date" value={filters.date_from} onChange={update}/></label>
      <label>To (UTC)<input name="date_to" type="date" value={filters.date_to} onChange={update}/></label>
      <div className="journal-filter-actions"><button className="journal-apply" disabled={busy}>{busy?"Loading…":"Apply filters"}</button><button type="button" disabled={busy} onClick={()=>{setFilters({...EMPTY});load(EMPTY,0);}}>Clear filters</button></div>
    </form>
    <div className="journal-results-toolbar"><p role="status">{busy?"Loading journal…":result.total?`Showing ${result.offset+1}–${result.offset+result.entries.length} of ${result.total} entries`:"No matching entries"}</p><div><button type="button" disabled={busy||!!exporting} onClick={()=>exportRows('csv')}><Download size={14}/>{exporting==='csv'?"Preparing…":"CSV"}</button><button type="button" disabled={busy||!!exporting} onClick={()=>exportRows('pdf')}><Download size={14}/>{exporting==='pdf'?"Preparing…":"PDF"}</button></div></div>
    <p className="journal-export-note">Exports include all matching entries, up to 500, with saved results and feedback.</p>
    {error&&<p className="dashboard-alert error" role="alert">{error}</p>}{message&&<p className="feedback-message" role="status">{message}</p>}
    {result.entries.length?<JournalEntries entries={result.entries}/>:!busy&&<p className="journal-no-results">{hasEntries?"Try another search or clear your filters.":"Your first saved reflection belongs here."}</p>}
    {result.total>result.limit&&<nav className="journal-pagination" aria-label="Journal pages"><button type="button" disabled={busy||result.offset===0} onClick={()=>load(applied.current,Math.max(0,result.offset-result.limit))}><ChevronLeft size={15}/>Previous page</button><span>Page {Math.floor(result.offset/result.limit)+1} of {Math.ceil(result.total/result.limit)}</span><button type="button" disabled={busy||!result.has_more} onClick={()=>load(applied.current,result.offset+result.limit)}>Next page<ChevronRight size={15}/></button></nav>}
    {hasEntries&&<button className="delete-history" disabled={deleting} onClick={onDelete}>Delete all journal entries</button>}
  </div>;
}
