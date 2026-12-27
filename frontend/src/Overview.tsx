import {useEffect,useState} from "react";
import {ArrowRight, Plus, FileSpreadsheet, CheckCircle2, ScanLine, AlertTriangle, FileJson, FileText} from "lucide-react";
import type {DatasetProfile, ProcessResult} from "./types";
import {request} from "./api";
import {library,storageKey} from "./templates";

type Revision={quality:number; remaining:number; id:string};
type Props={profile:DatasetProfile|null; result:ProcessResult|null; onStart:()=>void; resume:()=>void};

export function Overview({profile,result,onStart,resume}:Props){
  const [history,setHistory]=useState<Revision[]>([]);
  const [error,setError]=useState("");
  useEffect(()=>{
    if(!result)return;
    let active=true;
    request<Revision[]>("/api/repairs/"+result.process_id+"/versions")
      .then(items=>{if(active)setHistory(items.slice(0,items.findIndex(i=>i.id===result.process_id)+1))})
      .catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[result]);
  const accepted=result?Math.round(result.accepted_rows*100/result.total_rows):0;
  const groups=new Map<string,number>();
  for(const issue of result?.quarantine ?? [])groups.set(issue.reason_code,(groups.get(issue.reason_code)??0)+1);
  const missing=profile?.columns.slice().sort((a,b)=>b.missing_count-a.missing_count).slice(0,6) ?? [];
  const stats=[
    [FileSpreadsheet,"Source rows",profile?.row_count,profile?.column_count+" columns"],
    [CheckCircle2,"Accepted",result?.accepted_rows,accepted+"% of rows"],
    [AlertTriangle,"Quarantined",result?.quarantined_rows,result?.quarantine_count+" open issues"],
    [ScanLine,"Completeness",result?.quality_score+"%",result?.missing_values+" unfilled mapped cells"]
  ] as const;
  let saved:ReturnType<typeof library>;
  try{saved=library(localStorage.getItem(storageKey))}catch{saved=[]}
  const latest=saved.sort((a,b)=>b.modified.localeCompare(a.modified))[0];
  const names=new Set(profile?.columns.map(c=>c.name));
  const prior=new Set(latest?.columns.map(c=>c.header));
  return <div className="overview fade-in">
    <div className="rs-bar">
      <div><div className="kicker">WORKSPACE OVERVIEW</div><h1>{result?"Data quality":"Prepare supplier data"}</h1>
        <p>{profile?.filename ?? "Standardize inventory files with a review step before any change."}</p></div>
      <button className="button button-primary" onClick={onStart}><Plus size={17}/>New data job</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {profile && result ? <>
      <div className="stat-strip">{stats.map(([Icon,label,value,note])=><section key={label}>
        <span><Icon size={17}/>{label}</span><b>{value?.toLocaleString()}</b><small>{note}</small>
      </section>)}</div>
      <div className="overview-grid">
        <section><h2>Row acceptance</h2>
          <div className="ring-row"><div className="donut" style={{background:"conic-gradient(var(--good) "+accepted+"%, var(--warn) 0)"}}><b>{accepted}%</b></div>
            <div><p>Accepted <b>{result.accepted_rows}</b></p><p>Quarantined <b>{result.quarantined_rows}</b></p>
            <p>Original duplicates <b>{profile.duplicate_rows}</b></p></div></div>
        </section>
        <section><h2>Missing source values</h2><p>Original upload · up to six columns</p>
          {missing.map(c=><div className="distribution" key={c.name}><span>{c.name}</span><progress value={c.missing_count} max={profile.row_count}/><b>{c.missing_count}</b></div>)}
        </section>
        <section><h2>Validation issues</h2><p>{result.quarantine_count>200?"First 200 issues only":"Current result · by category"}</p>
          {[...groups].map(([name,n])=><div className="distribution" key={name}><span>{name.replaceAll("_"," ").toLowerCase()}</span><progress value={n} max={result.quarantine.length}/><b>{n}</b></div>)}
          {!groups.size && <p>No quarantined cells</p>}
        </section>
        <section><h2>Processing history</h2>
          {!!history.length && <><p>Original → version {history.length}</p>
            <div className="comparison">Open issues <b>{history[0].remaining} → {result.quarantine_count}</b></div>
            <div className="comparison">Completeness <b>{history[0].quality} → {result.quality_score} percent</b></div></>}
          <p>Mapped fields · {Math.round(result.mapping_coverage*5)} of 5</p>
          {latest && <p>Header comparison with {latest.name} · {[...names].filter(n=>!prior.has(n)).length} added, {[...prior].filter(n=>!names.has(n)).length} absent</p>}
        </section>
      </div>
      <button className="button button-primary" onClick={resume}>Review current result <ArrowRight size={16}/></button>
    </> : <section className="intro">
      <div className="kicker">INVENTORY STANDARDIZATION</div>
      <h2>One schema for every supplier.</h2>
      <p>Inspect the columns, confirm suggested matches and resolve rejected values. Download the cleaned inventory and its audit trail.</p>
      <button onClick={profile?resume:onStart}>{profile?"Resume review":"Choose a file or sample"} <ArrowRight size={16}/></button>
      <div className="format-list"><span><FileText/>CSV</span><span><FileSpreadsheet/>XLSX</span><span><FileJson/>JSON</span></div>
    </section>}
    <p>Temporary session · Download your work before leaving. The PostgreSQL foundation does not save this workspace.</p>
  </div>
}
