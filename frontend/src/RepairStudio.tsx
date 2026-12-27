import { useEffect, useReducer, useState } from "react";
import { API_URL, exportUrl, request } from "./api";
import { draft, empty } from "./repairDraft";
import type { ProcessResult, QuarantineEntry } from "./types";
import "./repair.css";

type Issue = QuarantineEntry & {
  resolved: boolean; corrected: string | null;
  suggestion: null | { proposal: string; reason: string; evidence: string };
};
type Page = { items: Issue[]; total: number; columns: string[]; errors: string[] };
type Version = { id: string; timestamp: string; remaining: number; accepted: number; quality: number; restored_from: string | null };
type Impact = {
  preview_id: string | null; proposed: number; valid: number; rejected: number;
  accepted_gain: number; remaining: number; before: number; projected: number;
  errors: QuarantineEntry[]; introduced: QuarantineEntry[];
};
const key = (q: QuarantineEntry) => q.row_number + ":" + q.target_field;
const size = 6;

export function RepairStudio({ result, onResult }: { result: ProcessResult; onResult: (r: ProcessResult) => void }) {
  const path = "/api/repairs/" + result.process_id + "/";
  const [versions, setVersions] = useState<Version[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [filters, setFilters] = useState({ search: "", column: "", error: "", status: "all" });
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page>();
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [impact, setImpact] = useState<Impact>();
  const [state, dispatch] = useReducer(draft, empty);
  const drafts = Object.values(state.cells);
  const total = versions[0]?.remaining ?? result.quarantine_count;
  const query = new URLSearchParams({...filters, offset: String(offset), limit: String(size)}).toString();

  useEffect(() => {
    let active = true;
    request<Version[]>(path+"versions").then(v => { if (active) setVersions(v); })
      .catch(e => { if (active) setMessage(e.message); });
    return () => { active = false; };
  }, [path, refresh]);

  useEffect(() => {
    const controller = new AbortController();
    setFailure("");
    setPage(undefined);
    const timer = setTimeout(() => {
      request<Page>(path+"issues?"+query, {signal: controller.signal})
        .then(p => { if (!controller.signal.aborted) setPage(p); })
        .catch(e => { if (!controller.signal.aborted) setFailure(e.message); });
    }, 150);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [path, query]);

  function filter(field: keyof typeof filters, value: string) {
    setFilters({...filters, [field]: value});
    setOffset(0);
  }
  function change(action: Parameters<typeof draft>[1]) {
    setImpact(undefined);
    setMessage("");
    dispatch(action);
  }
  async function submit(action: "preview" | "apply" | "restore", version?: string) {
    if (busy) return;
    if (action === "apply" && !window.confirm("Apply these validated corrections as a new version?")) return;
    if (action === "restore" && !window.confirm("Restore this version and discard all drafts?")) return;
    setBusy(true);
    setMessage("");
    const edits = drafts.map(({row, source, target, value, reason}) => ({row, source, target, value, reason}));
    const body = action === "restore" ? {version, approved:true} :
      action === "apply" ? {edits, approved:true, preview_id:impact?.preview_id} : {edits};
    const init = {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)};
    try {
      if (action === "preview") setImpact(await request<Impact>(path+action,init));
      else onResult(await request<ProcessResult>(path+action,init));
    } catch (e) {
      setImpact(undefined);
      setMessage((e as Error).message);
      setRefresh(n=>n+1);
    } finally { setBusy(false); }
  }

  if (!total && versions.length === 1) return <p>Data Repair Studio · No quarantined cells</p>;
  return <section id="repairs" className="repair-studio" aria-label="Data Repair Studio">
    <div className="rs-bar"><h2>Data Repair Studio</h2><strong>Version {versions.findIndex(v => v.id === result.process_id)+1 || "…"}</strong></div>
    <div className="rs-stats">
      <span>Total issues<b>{total}</b></span><span>Resolved<b>{total-result.quarantine_count}</b></span>
      <span>Remaining<b>{result.quarantine_count}</b></span><span>Affected rows<b>{result.quarantined_rows}</b></span>
      <span>Completeness<b>{versions[0]?.quality ?? result.quality_score}% → {result.quality_score}%</b></span>
    </div>
    <fieldset disabled={busy}>
      <div className="rs-filters">
        <input aria-label="Search issues" placeholder="Search row, column or value" type="search" maxLength={255} value={filters.search} onChange={e=>filter("search",e.target.value)} />
        <select aria-label="Issue column" value={filters.column} onChange={e=>filter("column",e.target.value)}>
          <option value="">All columns</option>{page?.columns.map(c=><option key={c}>{c}</option>)}
        </select>
        <select aria-label="Issue type" value={filters.error} onChange={e=>filter("error",e.target.value)}>
          <option value="">All errors</option>{page?.errors.map(c=><option value={c} key={c}>{c.replaceAll("_"," ").toLowerCase()}</option>)}
        </select>
        <select aria-label="Resolution status" value={filters.status} onChange={e=>filter("status",e.target.value)}>
          <option value="all">All statuses</option><option value="remaining">Remaining</option><option value="resolved">Resolved</option>
        </select>
      </div>
      <div className="rs-bar">
        <strong>{drafts.length} drafts / 100</strong>
        <button disabled={!state.past.length} onClick={()=>change({type:"undo"})}>Undo</button>
        <button disabled={!state.future.length} onClick={()=>change({type:"redo"})}>Redo</button>
        <button disabled={!drafts.length} onClick={()=>change({type:"discard"})}>Discard all</button>
        <button className="rs-primary" disabled={!drafts.length || drafts.some(e=>!e.value.trim() || e.value===e.original)} onClick={()=>submit("preview")}>Preview impact</button>
        <button className="rs-primary" disabled={!impact?.preview_id} onClick={()=>submit("apply")}>Apply corrections</button>
      </div>
      {impact && <div className="rs-impact" role="status">
        <strong>{impact.proposed} proposed · {impact.valid} valid · {impact.rejected} rejected · {impact.accepted_gain} newly accepted {impact.accepted_gain === 1 ? "row" : "rows"} · {impact.remaining} remaining issues</strong>
        <div>Projected completeness {impact.before}% → {impact.projected}% · {impact.introduced.length} new problems</div>
        {drafts.map(d=><div key={d.row+":"+d.target}>Row {d.row} · {d.source} · {d.original || "Missing"} → <b>{d.value}</b> {d.reason}</div>)}
        {[...impact.errors,...impact.introduced].map(q=><div role="alert" key={key(q)}>Row {q.row_number} · {q.source_column} · {q.explanation}</div>)}
      </div>}
      {(message || failure) && <p role="alert">{message || failure}</p>}
      {busy && <p role="status">Validating version…</p>}
      {!page && !failure && <p role="status">Loading issues…</p>}
      {page?.total === 0 && <p>No matching issues. Try clearing the filters.</p>}
      {page?.items.map(q=>{
        const id = key(q);
        const label = q.source_column+" row "+q.row_number;
        const cell = state.cells[id];
        const suggestion = q.suggestion;
        const invalid = impact?.errors.find(e=>key(e)===id);
        function update(value:string, reason = cell?.reason || "") {
          change({type:"set", key:id, edit:{row:q.row_number, source:q.source_column, target:q.target_field!, original:q.raw_value || "", value, reason}});
        }
        return <article key={id}>
          <div><strong>Row {q.row_number} · {q.source_column}</strong><div>Original <code>{q.raw_value || "Missing"}</code></div><small>{q.explanation}</small></div>
          {q.resolved ? <div><strong>Resolved</strong><div>{q.corrected ?? "Linked issue cleared"}</div></div> : <>
            <div>{suggestion ? <>
              <strong>{suggestion.reason} · Review</strong><small>{suggestion.evidence}</small>
              <button disabled={!cell && drafts.length>=100} onClick={()=>update(suggestion.proposal,suggestion.reason)}>Use {suggestion.proposal}</button>
            </> : <small>Manual input required. Check the supplier record.</small>}</div>
            <div>
              <input aria-label={"Correction for "+label} disabled={!cell && drafts.length>=100} maxLength={1024} placeholder="Enter correction" value={cell?.value ?? ""} onChange={e=>update(e.target.value,cell?.reason===suggestion?.reason ? "" : cell?.reason)} />
              {cell && <>
                {(!cell.value.trim() || cell.value===cell.original || invalid) && <small role="alert">{invalid?.explanation || "Enter a changed, nonblank value."}</small>}
                <input aria-label={"Reason for "+label} maxLength={255} placeholder="Reason (optional)" value={cell.reason} onChange={e=>update(cell.value,e.target.value)} />
                <button aria-label={"Reset "+label} onClick={()=>change({type:"set",key:id})}>Reset</button>
              </>}
            </div>
          </>}
        </article>;
      })}
      {page && page.total>0 && <div className="rs-bar">
        <span>{offset+1}–{Math.min(offset+size,page.total)} of {page.total} issues</span>
        <button disabled={!offset} onClick={()=>setOffset(offset-size)}>Previous issues</button>
        <button disabled={offset+size>=page.total} onClick={()=>setOffset(offset+size)}>Next issues</button>
      </div>}
      <details open={versions.length > 0 && versions[versions.length-1].id !== result.process_id}><summary>Version history ({versions.length})</summary>
        {versions.map((v,i)=><div key={v.id} className="rs-bar">
          <strong>Version {i+1}{v.restored_from && " · Restored"}</strong>
          {new Date(v.timestamp).toLocaleString()} · {v.remaining} issues · {v.accepted} accepted · {v.quality}% complete
          {i<versions.length-1 && <button onClick={()=>submit("restore",v.id)}>Restore version {i+1}</button>}
          {i===versions.length-1 && v.id!==result.process_id && <button onClick={()=> (drafts.length === 0 || window.confirm("Discard drafts and load the latest version?")) && request<ProcessResult>("/api/repairs/"+v.id+"/result").then(onResult).catch(e=>setMessage(e.message))}>Load latest</button>}
        </div>)}
      </details>
    </fieldset>
    <div className="rs-bar"><a href={exportUrl(result.process_id,"cleaned.csv")}>Download corrected CSV</a>
      <a href={API_URL+path+"report.csv"}>Correction report CSV</a><a href={API_URL+path+"report.json"}>Correction report JSON</a></div>
  </section>;
}
