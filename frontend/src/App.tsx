import { Assistant } from "./Assistant";
import { RepairStudio } from "./RepairStudio";
import { TemplatePanel } from "./TemplatePanel";
import { useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import {
  ArrowDownToLine, ArrowRight, ArrowUpRight, BadgeCheck, BarChart3,
  Check, CheckCircle2, ChevronDown, CircleAlert, ClipboardCheck, FileSpreadsheet,
  FileUp, HelpCircle, LayoutDashboard, LoaderCircle, LockKeyhole, Menu, Plus,
  RefreshCw, ShieldCheck, Sparkles, WandSparkles, X,
} from "lucide-react";
import { WorkbookPicker, ExportPicker, inspectBook, type Book } from "./Formats";
import { API_URL, exampleCsvUrl, exportUrl, processCsv, suggestMappings, uploadCsv } from "./api";
import { DataTable } from "./components/DataTable";
import type { DatasetProfile, Mapping, ProcessResult } from "./types";
import "./mapping.css";

type View = "dashboard" | "workflow";
type Step = "upload" | "mapping" | "results";

const targetFields = [
  { name: "name", label: "Product name", detail: "Required · text", type: "Aa" },
  { name: "sku", label: "SKU", detail: "Product identifier", type: "ID" },
  { name: "price", label: "Unit price", detail: "Currency · number", type: "$" },
  { name: "stock", label: "Available stock", detail: "Whole number", type: "#" },
  { name: "date", label: "Record date", detail: "YYYY-MM-DD", type: "◷" },
];

function App() {
  const [view, setView] = useState<View>("dashboard");
  const [step, setStep] = useState<Step>("upload");
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [mappings, setMappings] = useState<Mapping[]>([]);
  const [result, setResult] = useState<ProcessResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [suggestionFailed, setSuggestionFailed] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [previewTab, setPreviewTab] = useState<"cleaned" | "original">("cleaned");
  const [mobileMenu, setMobileMenu] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const generation = useRef(0);
  const [provider, setProvider] = useState("");
  const [pending, setPending] = useState("");
  const [reviewed, setReviewed] = useState(false);

  // Every edit, reset or newer operation invalidates all previous completions,
  // including their error and finally handlers.
  function invalidate() {
    generation.current += 1;
    setResult(null);
    setError("");
    setReviewed(false);
    setIsLoading(false);
    setPending("");
    return generation.current;
  }

  async function requestSuggestions(upload: DatasetProfile, remote = false) {
    const ticket = invalidate();
    setPending("Finding matches…");
    setIsLoading(true);
    try {
      const reply = await suggestMappings(upload.upload_id, remote);
      if (ticket !== generation.current) return;
      setMappings(reply.mappings);
      setProvider(reply.provider);
      setSuggestionFailed(false);
    } catch (err) {
      if (ticket !== generation.current) return;
      setSuggestionFailed(!remote);
      setError(err instanceof Error ? err.message : "Choose source columns manually.");
    } finally {
      if (ticket === generation.current) setIsLoading(false);
    }
  }

  const [book,setBook] = useState<Book>();
  const [source,setSource] = useState("");
  async function handleFile(file?: File, sheet?: string, header=1, commit=false) {
    if (!file) return;
    const ticket = invalidate();
    setIsLoading(true);
    try {
      setBook(undefined);
      setProfile(null);
      setSource(file.name+" · "+file.size.toLocaleString()+" bytes"+(sheet ? " · "+sheet+" · header "+header : ""));
      const query = sheet ? "?"+new URLSearchParams({sheet,header:String(header)}) : "";
      if (/\.xlsx$/i.test(file.name) && !commit) {
        const info = await inspectBook(file,query);
        if(ticket===generation.current) setBook({...info,file,header});
        return;
      }
      const uploaded = await uploadCsv(file,query);
      if (ticket !== generation.current) return;
      setProfile(uploaded);
      setProvider("manual");
      setMappings(targetFields.map((field) => ({
        target_field: field.name, source_column: null, confidence: 0,
        explanation: "Choose a source column manually.", status: "unmapped",
      })));
      setSuggestionFailed(false);
      setStep("mapping");
      await requestSuggestions(uploaded);
    } catch (err) {
      if (ticket !== generation.current) return;
      setError(err instanceof Error ? err.message : "The file could not be uploaded.");
      if (fileInput.current) fileInput.current.value = "";
    } finally {
      if (ticket === generation.current) setIsLoading(false);
    }
  }

  async function runProcessing() {
    if (!profile || !canProcess || isLoading) return;
    const ticket = invalidate();
    setPending("Cleaning…");
    setIsLoading(true);
    try {
      const processed = await processCsv(profile.upload_id, mappings);
      if (ticket !== generation.current) return;
      setResult(processed);
      setStep("results");
      setPreviewTab("cleaned");
    } catch (err) {
      if (ticket !== generation.current) return;
      setError(err instanceof Error ? err.message : "Processing failed.");
    } finally {
      if (ticket === generation.current) setIsLoading(false);
    }
  }

  function startOver() {
    setBook(undefined);
    setSource("");
    invalidate();
    setProfile(null);
    setMappings([]);
    setProvider("");
    setSuggestionFailed(false);
    setStep("upload");
    if (fileInput.current) fileInput.current.value = "";
  }

  function updateMapping(target: string, source: string) {
    invalidate();
    setSuggestionFailed(false);
    setProvider("manual");
    if (target === "currency") {
      setMappings(current => current.map(item => item.target_field === "price"
        ? { ...item, currency_column: source || undefined } : item));
      return;
    }
    setMappings((current) => current.map((item) => item.target_field === target
      ? {
          ...item,
          source_column: source || null,
          currency_column: undefined,
          confidence: 0,
          status: source ? "suggested" : "unmapped",
          explanation: source ? "Selected manually by you." : "Choose a source column or leave this field unmapped.",
          suggested_transformation: null,
        }
      : item.source_column === source && source
        ? { ...item, source_column: null, confidence: 0, status: "unmapped", explanation: "This column is already assigned to another field.", suggested_transformation: null }
        : item));
  }

  const selectedSources = mappings.flatMap(m => [m.source_column, m.currency_column].filter((s): s is string => Boolean(s)));
  const canProcess = reviewed && Boolean(mappings.find((item) => item.target_field === "name")?.source_column);

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileMenu ? "sidebar-open" : ""}`}>
        <div className="brand-lockup">
          <div className="brand-mark"><span></span><span></span><span></span><span></span></div>
          <span className="brand-name">formadata</span>
          <button className="icon-button mobile-close" onClick={() => setMobileMenu(false)} aria-label="Close menu"><X size={17} /></button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <button className={`nav-link ${view === "dashboard" ? "nav-active" : ""}`} onClick={() => { setView("dashboard"); setMobileMenu(false); }}><LayoutDashboard size={17} />Overview</button>
        <button className={`nav-link ${view === "workflow" ? "nav-active" : ""}`} onClick={() => { setView("workflow"); setMobileMenu(false); }}><FileSpreadsheet size={17} />Data workspace</button>
        <div className="sidebar-bottom">
          <a className="sidebar-help" href="https://github.com/charan32162/FormaData/blob/main/docs/demo-guide.md" target="_blank" rel="noreferrer"><div className="help-icon"><HelpCircle size={16} /></div><div><strong>Need a hand?</strong><span>Read the quick-start guide</span></div><ArrowUpRight size={14} /></a>
          <div className="profile-row"><div className="avatar">FD</div><div className="profile-copy"><strong>Local workspace</strong><span>Single-process MVP</span></div><ChevronDown size={15} className="muted-icon" /></div>
        </div>
      </aside>
      {mobileMenu && <button className="mobile-backdrop" onClick={() => setMobileMenu(false)} aria-label="Close menu" />}
      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left"><button className="icon-button mobile-menu" onClick={() => setMobileMenu(true)} aria-label="Open menu"><Menu size={19} /></button><span className="crumb">Workspace</span><span className="crumb-separator">/</span><span className="crumb-current">{view === "dashboard" ? "Overview" : "Data workspace"}</span></div>
          <div className="topbar-right"><span className="secure-label"><LockKeyhole size={13} />Temporary workspace</span><div className="avatar top-avatar">FD</div></div>
        </header>
        <div className="page-content">
          {view === "dashboard"
            ? <Dashboard result={result} onStart={() => { startOver(); setView("workflow"); }} />
            : <Workflow
                intake={<>{source && <p className="phase-note">{source}</p>}
                  {book && <WorkbookPicker book={book} choose={handleFile}/>}</>}
                repairs={result && <RepairStudio key={result.process_id} result={result}
                  onResult={next => setResult(current => current?.process_id === result.process_id ? next : current)} />}
                templates={profile && <TemplatePanel key={profile.upload_id} profile={profile} mappings={mappings}
                  busy={isLoading} complete={Boolean(result)} apply={next => {
                    invalidate();
                    setSuggestionFailed(false);
                    setMappings(next);
                    setProvider("manual");
                    setStep("mapping");
                  }} />}
                step={step} profile={profile} mappings={mappings} result={result}
                isLoading={isLoading} error={error} dragging={dragging}
                setDragging={setDragging} fileInput={fileInput} setStep={setStep}
                setError={setError} suggestionFailed={suggestionFailed} retrySuggestions={() => profile && requestSuggestions(profile)}
                requestRemote={() => profile && requestSuggestions(profile, true)}
                provider={provider} pending={pending} reviewed={reviewed} setReviewed={setReviewed}
                handleFile={handleFile} startOver={startOver}
                updateMapping={updateMapping} selectedSources={selectedSources}
                canProcess={canProcess} runProcessing={runProcessing}
                previewTab={previewTab} setPreviewTab={setPreviewTab}
              />}
        </div>
      </main>
    </div>
  );
}

function Dashboard({ onStart, result }: { onStart: () => void; result: ProcessResult | null }) {
  return (
    <div className="dashboard-page fade-in">
      <div className="page-heading">
        <div><div className="eyebrow"><span className="eyebrow-dot"></span>YOUR DATA, IN GOOD SHAPE</div><h1>Good morning, <span className="heading-soft">let’s get to work.</span></h1><p>Turn inconsistent spreadsheets into data you can trust.</p></div>
        <button className="button button-primary" onClick={onStart}><Plus size={17} />New data job</button>
      </div>
      <section className="hero-card">
        <div className="hero-copy"><div className="hero-kicker"><Sparkles size={14} /> A smarter way to standardize</div><h2>Make messy data<br />make sense.</h2><p>Bring your supplier files in. Get clean, consistent data out—with a human in control at every step.</p><button className="button button-white" onClick={onStart}>Start a data job<ArrowRight size={16} /></button><div className="hero-assurance"><ShieldCheck size={14} /> Illustrative preview · Local suggestions by default.</div></div>
        <div className="hero-visual" aria-hidden="true"><div className="orbit orbit-one"></div><div className="orbit orbit-two"></div><div className="visual-card messy-card"><div className="visual-card-head"><span className="mini-dot dot-coral"></span><span className="mini-dot dot-amber"></span><span className="mini-dot dot-mint"></span><span>vendor_upload.csv</span></div><div className="visual-row"><span>Item Desc.</span><span>Unit Cost</span><span>Avail.</span></div><div className="visual-row"><span>Desk Lamp</span><span>$1,200.00</span><span>008</span></div><div className="visual-row"><span>Side table</span><span>₹ 840</span><span>12</span></div><div className="visual-row dim-row"><span>Wall clock</span><span>1,050.00</span><span>—</span></div></div><div className="transform-arrow"><WandSparkles size={17} /></div><div className="visual-card clean-card"><div className="clean-head"><div className="clean-check"><Check size={12} /></div><span>Ready to use</span></div><div className="clean-row"><span>Product</span><strong>Desk Lamp</strong></div><div className="clean-row"><span>Price</span><strong>$1,200.00</strong></div><div className="clean-row"><span>Stock</span><strong>8 units</strong></div><div className="clean-row"><span>Status</span><span className="clean-status">Validated</span></div></div><div className="floating-badge"><div className="badge-icon"><BadgeCheck size={17} /></div><div><strong>Human approved</strong><span>Mapping reviewed</span></div></div></div>
        <div className="hero-decoration decoration-one"></div><div className="hero-decoration decoration-two"></div>
      </section>
      <div className="section-title-row"><div><h2 className="section-title">Your workspace</h2><p className="section-subtitle">A clear view of where things stand.</p></div><span className="period-label">{result ? "Current result" : "Ready for upload"}</span></div>
      <div className="metrics-grid">
        <Metric icon={<FileSpreadsheet size={17} />} label="Rows accepted" value={result?.accepted_rows.toLocaleString() ?? "—"} note="Current result" tone="blue" />
        <Metric icon={<ClipboardCheck size={17} />} label="Rows validated" value={result?.processed_rows.toLocaleString() ?? "—"} note="Includes quarantined rows" tone="green" />
        <Metric icon={<BarChart3 size={17} />} label="Mapped completeness" value={result ? result.quality_score + "%" : "—"} note="Filled cells in mapped fields" tone="violet" />
      </div>
      <section className="getting-started"><div className="getting-icon"><FileUp size={19} /></div><div className="getting-copy"><strong>Start a new import</strong><span>Drop in a file and FormaData will profile it, suggest a schema mapping, then let you review before anything changes.</span></div><button className="text-button" onClick={onStart}>Upload a file<ArrowRight size={15} /></button></section>
      <div className="principle-line"><span className="principle-mark"><ShieldCheck size={15} /></span><span><strong>AI suggests.</strong> Python executes. Validation verifies. <strong>You approve.</strong></span></div>
    </div>
  );
}

function Metric({ icon, label, value, note, tone }: { icon: ReactNode; label: string; value: string; note: string; tone: string }) {
  return <div className="metric-card"><div className={`metric-icon ${tone}`}>{icon}</div><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-note">{note}</div></div>;
}

interface WorkflowProps {
  intake: ReactNode;
  repairs: ReactNode;
  templates: ReactNode;
  step: Step; profile: DatasetProfile | null; mappings: Mapping[]; result: ProcessResult | null;
  isLoading: boolean; error: string; dragging: boolean; setDragging: (value: boolean) => void;
  fileInput: RefObject<HTMLInputElement>; setStep: (step: Step) => void;
  setError: (message: string) => void;
  provider: string; pending: string; requestRemote: () => void;
  reviewed: boolean; setReviewed: (value: boolean) => void;
  suggestionFailed: boolean; retrySuggestions: () => void;
  handleFile: (file?: File) => void; startOver: () => void;
  updateMapping: (target: string, source: string) => void; selectedSources: string[];
  canProcess: boolean; runProcessing: () => void;
  previewTab: "cleaned" | "original"; setPreviewTab: (tab: "cleaned" | "original") => void;
}

function Workflow(props: WorkflowProps) {
  const { step, profile, mappings, result, isLoading, error, dragging, setDragging, fileInput, setStep, setError, suggestionFailed, retrySuggestions, handleFile, startOver, updateMapping, selectedSources, canProcess, runProcessing, previewTab, setPreviewTab } = props;
  const { provider, pending, reviewed, setReviewed, requestRemote } = props;
  const stepIndex = step === "upload" ? 0 : step === "mapping" ? 1 : 2;
  return (
    <div className="workflow-page fade-in">
      <div className="workflow-heading"><div><div className="eyebrow"><span className="eyebrow-dot"></span>DATA WORKSPACE</div><h1>{step === "upload" ? "Start a new data job" : step === "mapping" ? "Review your mapping" : "Your data, cleaned up."}</h1><p>{step === "upload" ? "Choose CSV, XLSX or JSON. The assistant becomes available after validation." : step === "mapping" ? "A quick human check keeps your data in good hands." : "Your standardized file is ready to preview and export."}</p></div>{profile && <button className="button button-quiet" onClick={startOver}><RefreshCw size={15} />Start over</button>}</div>
      <div className="stepper">
        {[["upload", "Upload & profile"], ["mapping", "Review mapping"], ["results", "Clean & validate"]].map(([key, label], index) => (
          <button className={`stepper-item ${stepIndex === index ? "step-current" : stepIndex > index ? "step-done" : ""}`} key={key} disabled={(index === 1 && !profile) || (index === 2 && !result)} onClick={() => { if (index === 0) setStep("upload"); else if (index === 1 && profile) setStep("mapping"); else if (index === 2 && result) setStep("results"); }}>
            <span className="step-circle">{stepIndex > index ? <Check size={13} /> : `0${index + 1}`}</span><span>{label}</span>
          </button>
        ))}
        <div className="stepper-progress"><div style={{ width: `${stepIndex * 50}%` }} /></div>
      </div>
      {error && <div className="alert alert-error"><CircleAlert size={17} /><span>{error}</span>{suggestionFailed && step === "mapping" && <button className="retry-button" onClick={retrySuggestions} disabled={isLoading}>{isLoading ? "Retrying…" : "Retry suggestions"}</button>}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={15} /></button></div>}
      {props.intake}
      {step === "upload" && <UploadStep {...{ profile, isLoading, dragging, setDragging, fileInput, handleFile }} />}
      <div hidden={step === "upload"}>{props.templates}</div>
      {step === "mapping" && profile && <MappingStep {...{ profile, mappings, isLoading, updateMapping, selectedSources, canProcess, runProcessing, provider, reviewed, setReviewed, requestRemote, pending }} />}
      {step === "results" && result && profile && <Assistant key={"assistant-"+result.process_id} result={result} profile={profile} review={()=>setStep("mapping")}/>}
      {step === "results" && props.repairs}
      {step === "results" && result && profile && <ResultsStep {...{ result, profile, previewTab, setPreviewTab }} />}
      <div className="workflow-footnote"><ShieldCheck size={14} /><span>Temporary local workspace · Sessions may expire or be evicted. Keep your original file.</span></div>
    </div>
  );
}

function UploadStep({ profile, isLoading, dragging, setDragging, fileInput, handleFile }: Pick<WorkflowProps, "profile" | "isLoading" | "dragging" | "setDragging" | "fileInput" | "handleFile">) {
  return (
    <div className="upload-layout">
      <div className="upload-main">
        {!profile ? <>
          <div className={`dropzone ${dragging ? "dropzone-active" : ""}`} onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); handleFile(event.dataTransfer.files[0]); }} onClick={() => fileInput.current?.click()} role="button" tabIndex={0} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); fileInput.current?.click(); } }}>
            <input ref={fileInput} type="file" accept=".csv,.xlsx,.json" className="visually-hidden" onChange={(event) => handleFile(event.target.files?.[0])} />
            <div className="upload-icon">{isLoading ? <LoaderCircle size={23} className="spin" /> : <FileUp size={23} />}</div>
            <h2>{isLoading ? "Profiling your file…" : "Drop your inventory file here"}</h2><p>{isLoading ? "Checking columns and preparing a safe preview." : "or click to browse from your computer"}</p>
            {!isLoading && <button className="button button-primary" type="button" onClick={(event) => { event.stopPropagation(); fileInput.current?.click(); }}><Plus size={16} />Choose a file</button>}
            <div className="upload-limits"><span><CheckCircle2 size={13} />CSV · XLSX · JSON</span><span><CheckCircle2 size={13} />Up to 10 MB</span><span><CheckCircle2 size={13} />Up to 100,000 rows</span></div>
          </div>
          <a className="sample-download" href={exampleCsvUrl()}><ArrowDownToLine size={14} />Download the sample supplier CSV</a>
          <div className="rs-bar">{["xlsx","json"].map(ext=><a key={ext} className="sample-download" href={API_URL+"/api/examples/supplier."+ext}>Sample {ext.toUpperCase()}</a>)}</div>
          <div className="upload-security"><LockKeyhole size={15} /><span><strong>Remote AI disclosure.</strong> Matching starts locally. Remote suggestions require a separate request. Keep sensitive data local.</span></div>
        </> : <ProfileCard profile={profile} />}
      </div>
      <aside className="workflow-aside">
        <div className="aside-heading"><span className="aside-icon"><ClipboardCheck size={16} /></span><h3>What happens next</h3></div>
        <div className="aside-steps"><AsideStep number="01" title="Profile your file" body="We inspect the structure and show you a small preview." /><AsideStep number="02" title="Review the mapping" body="Get suggestions based on column names. You stay in control." /><AsideStep number="03" title="Clean & validate" body="Python applies predictable rules and flags anything unusual." /></div>
        <div className="aside-note"><ShieldCheck size={15} /><span>Unmapped source columns are omitted from the standardized file. Keep the original file.</span></div>
      </aside>
    </div>
  );
}

function AsideStep({ number, title, body }: { number: string; title: string; body: string }) {
  return <div className="aside-step"><span>{number}</span><div><strong>{title}</strong><p>{body}</p></div></div>;
}

function ProfileCard({ profile }: { profile: DatasetProfile }) {
  return <section className="profile-card card"><div className="profile-card-heading"><div className="file-icon"><FileSpreadsheet size={19} /></div><div><strong>{profile.filename}</strong><span>Ready to map</span></div><span className="ready-chip"><CheckCircle2 size={13} />Profiled</span></div><div className="profile-stats"><MiniStat value={profile.row_count.toLocaleString()} label="Rows" /><MiniStat value={profile.column_count} label="Columns" /><MiniStat value={profile.duplicate_rows} label="Duplicate rows" /></div><div className="profile-column-heading">TYPE HINTS · UP TO 256 NONBLANK VALUES <span>{profile.columns.length} total</span></div><div className="detected-columns">{profile.columns.map((column) => <div className="detected-column" key={column.name}><div><span className="column-name">{column.name}</span><span className={`type-badge type-${column.inferred_type}`}>{column.inferred_type}</span></div><span className="column-meta">{column.missing_count} missing</span></div>)}</div><div className="sample-preview"><strong>Sample rows</strong><DataTable rows={profile.preview.slice(0, 3)} columns={profile.columns.map((column) => column.name)} /></div></section>;
}

function MiniStat({ value, label }: { value: string | number; label: string }) {
  return <div className="mini-stat"><strong>{value}</strong><span>{label}</span></div>;
}

function isCurrencyHeader(name: string) {
  return /(^|[^a-z])(currency|ccy)([^a-z]|$)/i.test(name.replace(/([a-z])([A-Z])/g, "$1 $2"));
}

function MappingStep({ profile, mappings, isLoading, updateMapping, selectedSources, canProcess, runProcessing, provider, reviewed, setReviewed, requestRemote, pending }: {
  profile: DatasetProfile;
  mappings: Mapping[];
  isLoading: boolean;
  updateMapping: (target: string, source: string) => void;
  selectedSources: string[];
  canProcess: boolean;
  runProcessing: () => void;
  provider: string; pending: string; requestRemote: () => void;
  reviewed: boolean; setReviewed: (value: boolean) => void;
}) {
  return (
    <div className="mapping-layout">
      <section className="mapping-card card">
        <div className="mapping-card-head"><div><div className="card-overline"><Sparkles size={14} />{provider === "mock" ? "LOCAL HEADER MATCHING" : provider === "manual" ? "MANUAL REVIEW" : "REMOTE SUGGESTIONS"}</div><h2>Match your columns</h2><p>We matched column names to Product Inventory. Check each one before continuing.</p></div><span className="schema-chip"><FileSpreadsheet size={14} />Product Inventory</span></div>
        <div className="mapping-table">
          <div className="mapping-table-head"><span>TARGET FIELD</span><span>YOUR COLUMN</span><span>MATCH SCORE</span></div>
          {targetFields.map((field) => {
            const mapping = mappings.find((item) => item.target_field === field.name);
            const confidence = mapping?.confidence ?? 0;
            const status = mapping?.status ?? "unmapped";
            const choices = mapping?.candidates ?? [];
            const active = choices.find(c => c.source_column === mapping?.source_column);
            const alternatives = choices.filter(c => c !== active);
            const review = status === "needs_review" || active?.requires_review;
            return <div className="mapping-row" key={field.name}>
              <div className="target-field"><span className="target-type">{field.type}</span>
                <div><strong>{field.label}</strong><span>{field.detail}</span></div>
              </div>
              <div className="mapping-source">
                <div className="mapping-select-wrap">
                  <select value={mapping?.source_column ?? ""} onChange={e => updateMapping(field.name, e.target.value)}
                    aria-label={`Source column for ${field.label}`}>
                    <option value="">Leave unmapped</option>
                    {profile.columns.map(c => <option key={c.name} value={c.name}
                      disabled={selectedSources.includes(c.name) && mapping?.source_column !== c.name}>{c.name}</option>)}
                  </select><ChevronDown size={14} />
                </div>
                <span className="mapping-explanation">{active?.explanation ?? mapping?.explanation}</span>
                {active?.warnings.map(w => <small className="match-warning" key={w}>{w}</small>)}
                {mapping?.suggested_transformation && <span className="mapping-explanation">Supported cleanup: {mapping.suggested_transformation.replaceAll("_", " ")}</span>}
              </div>
              <div className="confidence-cell">
                <span className={`mapping-status status-${review ? "needs_review" : status}`}>
                  {review ? "Review required" : mapping?.source_column && !confidence ? "Manual" : status}
                </span>
                {mapping?.source_column && <strong>{active || confidence ? `${Math.round((active?.score ?? confidence) * 100)}/100` : "Selected"}</strong>}
              </div>
              {alternatives.length > 0 && <details className="match-options">
                <summary>{alternatives.length} {alternatives.length === 1 ? "alternative" : "alternatives"} for {field.label}</summary>
                {alternatives.map(c => {
                  const taken = selectedSources.includes(c.source_column);
                  return <div className="candidate" key={c.source_column}>
                    <div><strong>{c.source_column}</strong> · {Math.round(c.score * 100)}/100 · {c.method}
                      <span className="mapping-explanation">{c.explanation}</span>
                      {c.warnings.map(w => <small key={w} className="match-warning">{w}</small>)}
                    </div>
                    <button className="button button-outline" disabled={taken}
                      aria-label={`Use ${c.source_column} for ${field.label}`}
                      onClick={() => updateMapping(field.name, c.source_column)}>{taken ? "Already used" : "Select"}</button>
                  </div>;
                })}
              </details>}
            </div>;
          })}
        </div>
        {mappings.some(m => m.target_field === "price" && m.source_column) &&
          profile.columns.some(c => isCurrencyHeader(c.name)) && (
          <label className="phase-note">Currency source for price
            <select value={mappings.find(m => m.target_field === "price")?.currency_column ?? ""}
              onChange={e => updateMapping("currency", e.target.value)}>
              <option value="">Use price header and cell only</option>
              {profile.columns.filter(c => isCurrencyHeader(c.name)).map(c =>
                <option key={c.name} value={c.name} disabled={mappings.some(m => m.source_column === c.name)}>{c.name}</option>
              )}
            </select>
          </label>
        )}
        <div className="mapping-explainer">
          Local scores rank header, type and sample evidence. Remote scores are provider estimates. They are not calibrated probabilities.
          Price retains a currency column. Check mixed units and ambiguous symbols before use.
        </div>
        {profile.remote_available && provider === "mock" && (
          <div className="phase-note">
            Remote review shares column names, inferred types and up to three pattern-masked examples per column.
            Samples can reveal entire rows. This replaces the local suggestions.
            <button className="button button-outline" disabled={isLoading} onClick={requestRemote}>
              Share samples and request remote suggestions
            </button>
          </div>
        )}
        {profile.skipped_blank_records > 0 && <p className="phase-note">{profile.skipped_blank_records} empty CSV records skipped.</p>}
        <p className="phase-note">Excluded source columns: {profile.columns.filter(c => !selectedSources.includes(c.name)).map(c => c.name).join(", ") || "None"}</p>
        <label className="approval-check">
          <input type="checkbox" checked={reviewed} disabled={isLoading}
            onChange={(event) => setReviewed(event.target.checked)} />
          I reviewed every selected mapping, flagged match and excluded column.
        </label>
        <div className="mapping-actions">
          <span>{profile.row_count.toLocaleString()} rows · {profile.column_count} source columns</span>
          <button className="button button-primary" disabled={isLoading || !canProcess} onClick={runProcessing}>
            {isLoading ? <><LoaderCircle size={16} className="spin" />{pending}</> : <>Approve & clean<ArrowRight size={16} /></>}
          </button>
        </div>
        {!mappings.some(m => m.target_field === "name" && m.source_column) && <div className="inline-hint"><CircleAlert size={14} />Map a Product name column to continue. Other fields can stay unmapped.</div>}
      </section>
      <aside className="mapping-side card"><div className="mapping-side-icon"><ShieldCheck size={19} /></div><h3>You’re in control</h3><p>FormaData will only clean the fields you map. Unmapped fields stay empty in the output.</p><div className="side-divider"></div><div className="side-list"><span><CheckCircle2 size={15} />No AI-generated code</span><span><CheckCircle2 size={15} />Deterministic Python rules</span><span><CheckCircle2 size={15} />Every row stays in the export</span></div><div className="side-file"><FileSpreadsheet size={15} /><span>{profile.filename}</span><span className="side-file-size">{profile.filename.split(".").pop()?.toUpperCase()}</span></div></aside>
    </div>
  );
}

function ResultsStep({ result, profile, previewTab, setPreviewTab }: {
  result: ProcessResult;
  profile: DatasetProfile;
  previewTab: "cleaned" | "original";
  setPreviewTab: (tab: "cleaned" | "original") => void;
}) {
  return (
    <div id="downloads" className="results-page">
      <div className="results-success"><div className="success-check"><Check size={19} /></div><div><strong>Cleaning complete</strong><span>{profile.filename} was processed with deterministic Python rules.</span></div><span className="score-pill"><Sparkles size={13} />{result.quality_score}% mapped completeness</span></div>
      {result.currency_warnings.length > 0 && (
        <div className="phase-note currency-review" role="status">
          <strong>Review currency before combining prices.</strong> {result.currency_warnings.map(w => w.replaceAll("_", " ").toLowerCase()).join(" · ")}. No conversion was applied.
        </div>
      )}
      <div className="result-metrics"><ResultMetric label="Total rows" value={result.total_rows.toLocaleString()} icon={<FileSpreadsheet size={17} />} /><ResultMetric label="Accepted rows" value={result.accepted_rows.toLocaleString()} icon={<CheckCircle2 size={17} />} tone="green" /><ResultMetric label="Quarantined rows" value={result.quarantined_rows.toLocaleString()} icon={<CircleAlert size={17} />} tone={result.quarantined_rows ? "amber" : "green"} /><ResultMetric label="Missing mapped values" value={result.missing_values.toLocaleString()} icon={<CircleAlert size={17} />} tone={result.missing_values ? "amber" : "green"} /><ResultMetric label="Mapping coverage" value={`${Math.round(result.mapping_coverage * 100)}%`} icon={<BarChart3 size={17} />} tone="blue" /></div>
      <section className="preview-card card"><div className="preview-header"><div><h2>Review your data</h2><p>All {result.total_rows.toLocaleString()} rows remain in the cleaned export; rejected source values are preserved in quarantine.</p></div><div className="export-actions"><a className="button button-outline" href={exportUrl(result.process_id, "validation.json")}><ArrowDownToLine size={15} />Validation report</a><ExportPicker id={result.process_id}/></div></div><div className="preview-tabs"><button className={previewTab === "cleaned" ? "preview-tab active" : "preview-tab"} onClick={() => setPreviewTab("cleaned")}>Cleaned data <span>{result.columns.length} fields</span></button><button className={previewTab === "original" ? "preview-tab active" : "preview-tab"} onClick={() => setPreviewTab("original")}>Original data <span>{profile.column_count} fields</span></button><span className="preview-row-count">Showing first {Math.min(8, result.total_rows)} of {result.total_rows.toLocaleString()}</span></div><DataTable rows={previewTab === "cleaned" ? result.cleaned_preview : result.original_preview} columns={previewTab === "cleaned" ? result.columns : profile.columns.map((column) => column.name)} issues={result.issues} /></section>
      {result.quarantine_count > 0 && <section className="issues-card card"><div className="issues-heading"><div><div className="card-overline"><CircleAlert size={14} />RECOVERABLE QUARANTINE</div><h2>{result.quarantine_count} rejected value{result.quarantine_count === 1 ? "" : "s"} preserved</h2><p>Original values are retained separately from the cleaned dataset.</p></div><div className="quarantine-downloads"><a className="button button-outline" href={exportUrl(result.process_id, "quarantine.csv")}><ArrowDownToLine size={15} />Quarantine CSV</a><a className="button button-outline" href={exportUrl(result.process_id, "quarantine.json")}>JSON</a></div></div><div className="issues-table-wrap"><table className="issues-table"><thead><tr><th>ROW</th><th>SOURCE</th><th>ORIGINAL VALUE</th><th>REASON</th><th>EXPLANATION</th></tr></thead><tbody>{result.quarantine.map((item, index) => <tr key={`${item.row_number}-${item.source_column}-${index}`}><td>#{item.row_number}</td><td>{item.source_column}</td><td>{item.raw_value ?? "(empty)"}</td><td><span className="issue-field">{item.reason_code}</span></td><td>{item.explanation}</td></tr>)}</tbody></table>{result.quarantine_count > result.quarantine.length && <div className="issues-truncated">Showing first {result.quarantine.length} quarantined values. Download the report for the full list.</div>}</div></section>}
      <section className="issues-card card"><div className="issues-heading"><div><div className="card-overline"><ClipboardCheck size={14} />VALIDATION REPORT</div><h2>{result.issue_count ? `${result.issue_count} validation issue${result.issue_count === 1 ? "" : "s"} found` : "Everything looks good"}</h2><p>{result.invalid_rows ? "Review the rows below. They’re included in the export so no data is silently discarded." : "Your mapped rows passed the required validation checks."}</p></div><span className={result.invalid_rows ? "issues-count" : "issues-count issues-ok"}>{result.invalid_rows ? `${result.invalid_rows} rows` : <><CheckCircle2 size={14} />No issues</>}</span></div>
        {result.issues.length > 0 && <div className="issues-table-wrap"><table className="issues-table"><thead><tr><th>ROW</th><th>FIELD</th><th>WHAT TO CHECK</th></tr></thead><tbody>{result.issues.map((issue, index) => <tr key={`${issue.row_number}-${issue.field}-${index}`}><td>#{issue.row_number}</td><td><span className="issue-field">{issue.field.replaceAll("_", " ")}</span></td><td>{issue.message}</td></tr>)}</tbody></table>{result.issue_count > result.issues.length && <div className="issues-truncated">Showing first {result.issues.length} issues. Download the validation report for the full list.</div>}</div>}
      </section>
      <div className="export-scope-note"><ShieldCheck size={14} /><span>Export includes <strong>all rows</strong>, not just valid rows. Potential spreadsheet formulas are neutralized for safety.</span></div>
    </div>
  );
}

function ResultMetric({ label, value, icon, tone = "blue" }: { label: string; value: string; icon: ReactNode; tone?: string }) {
  return <div className="result-metric card"><div className={`result-metric-icon ${tone}`}>{icon}</div><span>{label}</span><strong>{value}</strong></div>;
}

export default App;
