import { useState } from "react";
import type { DatasetProfile, Mapping } from "./types";
import { compare, library, maxBytes, parseTemplate, snapshot, storageKey, validate } from "./templates";
import type { Template } from "./templates";

function read() {
  try {
    const raw = localStorage.getItem(storageKey);
    return { raw, items: library(raw), broken: false };
  } catch {
    return { raw: null, items: [] as Template[], broken: true };
  }
}

export function TemplatePanel({ profile, mappings, complete, busy, apply }: {
  profile: DatasetProfile; mappings: Mapping[]; complete: boolean;
  busy: boolean; apply: (next: Mapping[]) => void;
}) {
  const [data, setData] = useState(read);
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const [report, setReport] = useState<{ title: string; drift: ReturnType<typeof compare> }>();
  const selected = data.items.find(t => t.id === id) ?? data.items[0];
  const blocked = !mappings.some(m => m.target_field === "name" && m.source_column);

  function attempt(action: () => void) {
    setMessage("");
    try { action(); }
    catch (e) { setMessage(e instanceof Error ? e.message : "Unable to access browser storage."); }
  }

  function write(items: Template[], focus?: Template) {
    if (localStorage.getItem(storageKey) !== data.raw) throw Error("Templates changed elsewhere. Reload before editing.");
    const raw = JSON.stringify(items);
    library(raw);
    if (items.length) localStorage.setItem(storageKey, raw);
    else localStorage.removeItem(storageKey);
    setData(read());
    setId(focus?.id ?? "");
    setName("");
    setMessage(focus ? "Saved “" + focus.name + "”." : "Template deleted.");
  }

  function replace(next: Template) {
    write(data.items.map(t => t.id === next.id ? next : t), next);
  }

  function download(t: Template) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(validate(t))], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "inventory-template.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <section className="templates card" aria-label="Mapping templates">
    <strong>Mapping templates</strong>
    <p>Stored in this browser for this site. Anyone using this profile can see names, headers and rules.
      No rows or samples are saved. Keep sensitive details out of names and headers.</p>
    {data.broken ? <div>Saved templates are unreadable. Storage may be blocked.
      <button onClick={() => attempt(() => {
        if (confirm("Remove all local FormaData templates?")) {
          localStorage.removeItem(storageKey);
          setData(read());
        }
      })}>Clear local templates</button></div> : <>
      <div className="template-tools">
        {selected ? <>
          <select aria-label="Saved template" value={selected.id} onChange={e => { setId(e.target.value); setMessage(""); }}>
            {data.items.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <button disabled={busy} onClick={() => {
            const drift = compare(selected, profile, mappings);
            setReport({ title: selected.name, drift });
            setMessage("");
            apply(drift.mappings);
          }}>Apply template</button>
        </> : <span>No templates yet. Save one after approval.</span>}
        {complete && <>
          <input aria-label="Template name" placeholder="Supplier template name" maxLength={80}
            value={name} onChange={e => setName(e.target.value)} />
          <button onClick={() => attempt(() => {
            const next = snapshot(profile, mappings, name);
            write([...data.items, next], next);
          })}>Save as template</button>
          {selected && <button onClick={() => attempt(() => {
            if (confirm("Replace the mappings and headers in “" + selected.name + "”?"))
              replace(snapshot(profile, mappings, selected.name, selected));
          })}>Update template</button>}
        </>}
      </div>
      <details><summary>Manage templates</summary>
        <div className="template-tools">
          {selected && <>
            <button onClick={() => attempt(() => {
              const title = prompt("New template name", selected.name);
              if (title !== null) replace({ ...selected, name: title.trim(), modified: new Date().toISOString() });
            })}>Rename</button>
            <button onClick={() => attempt(() => download(selected))}>Export JSON</button>
            <button onClick={() => attempt(() => {
              if (confirm("Delete “" + selected.name + "” from this browser?"))
                write(data.items.filter(t => t.id !== selected.id));
            })}>Delete</button>
          </>}
          <label>Import JSON <input type="file" accept=".json" onChange={async e => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            if (file.size > maxBytes) return setMessage("Template exceeds 64 KiB.");
            try {
              const raw = await file.text();
              attempt(() => {
                const next = parseTemplate(raw);
                write([...data.items, next], next);
              });
            } catch { setMessage("Cannot read file."); }
          }} /></label>
        </div>
      </details>
    </>}
    <div role="status">{message}</div>
    {report && !complete && <div className="drift" role="status">
      <strong>{blocked ? "Blocking issue · map Product name" : report.drift.rows.length ? "Needs review" : "Compatible"} · {report.title}</strong>
      {report.drift.reordered && <p>Reordered columns matched by name.</p>}
      {report.drift.rows.map(([key, values]) => <p key={key}><b>{key}</b> · {values.join(", ")}</p>)}
      <p>Comparison at application time. Check changes below and approve this upload separately.</p>
    </div>}
  </section>;
}
