import {useEffect,useRef,useState} from "react";
import {MessageSquareText} from "lucide-react";
import {request} from "./api";
import {library, storageKey, type Template} from "./templates";
import type {ProcessResult,DatasetProfile} from "./types";

type Reply={version:string;answer:string;evidence:string[];mode:string;action:null|"repairs"|"mapping"|"history"|"downloads"};
type Turn=Reply & {question:string;templateName?:string};

export function Assistant({result,profile,review}:{result:ProcessResult;profile:DatasetProfile;review:()=>void}){
  const [turns,setTurns]=useState<Turn[]>([]);
  const [input,setInput]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [remote,setRemote]=useState(false);
  const [templates,setTemplates]=useState<Template[]>([]);
  const [choice,setChoice]=useState("");
  const pending=useRef(0);
  const version=result.process_id;
  useEffect(()=>{
    let active=true;
    async function verify(){
      if(!turns.length)return;
      if(document.hidden)return;
      try{
        const revisions=await request<{id:string}[]>("/api/repairs/"+version+"/versions");
        if(!active || revisions[revisions.length-1]?.id===version)return;
        clear();setError("A newer version exists. Open version history.");
      }catch(e){
        if(active){clear();setError((e as Error).message)}
      }
    }
    const interval=window.setInterval(verify,30000);
    document.addEventListener("visibilitychange",verify);
    return ()=>{active=false;clearInterval(interval);document.removeEventListener("visibilitychange",verify)};
  },[version,turns.length]);
  function refresh(){
    try {setTemplates(library(localStorage.getItem(storageKey)))}
    catch {setTemplates([]);setError("Template storage is unavailable. Other questions still work.")}
  }
  function clear(){
    pending.current++;
    setBusy(false); setError(""); setInput(""); setTurns([]);
  }
  async function ask(question:string){
    if(!question.trim() || busy)return;
    const ticket=++pending.current;
    setBusy(true);setError("");setInput(question);
    try{
      const template=templates.find(t=>t.id===choice);
      const reply=await request<Reply>("/api/assistant/"+version,{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({upload_id:profile.upload_id,question,remote,template:template?.columns ?? []})
      });
      if(ticket!==pending.current || reply.version!==version)return;
      setTurns(items=>[{...reply,question,templateName:template?.name},...items].slice(0,8));
      setInput("");
    }catch(e){
      if(ticket!==pending.current)return;
      setTurns([]);setError((e as Error).message);
    }finally{if(ticket===pending.current)setBusy(false)}
  }
  function navigate(action:Reply["action"]){
    if(action==="mapping"){review();return}
    const element=document.getElementById(action==="downloads"?"downloads":"repairs");
    if(!element)return;
    const history=element.querySelector("details");
    if(action==="history" && history)history.open=true;
    const target=action==="history" ? history : element;
    if(target){target.tabIndex=-1;target.focus();target.scrollIntoView({block:"start"})}
  }
  return <details className="assistant" onToggle={e=>{if(e.currentTarget.open)refresh()}}>
    <summary><MessageSquareText size={17} style={{display:"inline"}}/> Data Quality Assistant · {remote?"Remote routing requested":"Offline analysis"}</summary>
    <p>Ask about this result. Answers use the current version and original profile. Only you can approve changes.</p>
    <div className="rs-bar">
      {[result.quarantine_count?"What should I fix first?":"Can I safely export?", "Which columns have missing values?", "Compare versions", "Why was price recommended?"].map(q=>
        <button disabled={busy} key={q} onClick={()=>ask(q)}>{q}</button>)}
    </div>
    <form onSubmit={e=>{e.preventDefault();ask(input)}}>
      <input aria-label="Quality question" placeholder="Ask about prices, dates, duplicates or schema drift…" maxLength={350} value={input} disabled={busy} onChange={e=>setInput(e.target.value)}/>
      <div className="rs-bar">
        <button className="rs-primary" disabled={busy||!input.trim()}>{busy?"Checking evidence…":error?"Retry question":"Ask assistant"}</button>
        <button type="button" onClick={clear}>Clear conversation</button>
        <select aria-label="Comparison template" value={choice} onFocus={refresh} disabled={busy} onChange={e=>setChoice(e.target.value)}>
          <option value="">No template</option>{templates.map(t=><option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
      </div>
      {profile.remote_available && <label><input style={{width:"auto"}} type="checkbox" checked={remote} disabled={busy} onChange={e=>setRemote(e.target.checked)}/> I consent to sending each question to the configured provider for classification. Omit private information.</label>}
    </form>
    {error && <p role="alert">{error}</p>}
    <div aria-live="polite">{turns.map((t,i)=><section className="rs-impact" key={i}>
      <strong>{t.question}</strong>
      <p>{t.answer}</p>
      <ul>{t.evidence.map((fact,j)=><li key={j}>{fact}</li>)}</ul>
      <div className="rs-bar"><small>{t.mode} · Version {version.slice(0,8)} {t.templateName}</small>
        {t.action && (result.quarantine_count || document.getElementById("repairs") || ["mapping","downloads"].includes(t.action)) ?
          <button onClick={()=>navigate(t.action)}>Open {t.action}</button>:null}
      </div>
    </section>)}</div>
  </details>;
}
