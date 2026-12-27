import { useState } from "react";
import { FileJson, FileSpreadsheet, FileText } from "lucide-react";
import { request, exportUrl } from "./api";

export type Book = {file: File; header:number; sheets:string[]; selected:string; preview:string[][]; merged:boolean};
export function inspectBook(file: File, query:string) {
  const body=new FormData();
  body.append("file",file);
  return request<Omit<Book,"file"|"header">>("/api/workbooks"+query,{method:"POST",body});
}
export function WorkbookPicker({book,choose}:{book:Book;choose:(file:File,sheet:string,header:number,commit?:boolean)=>void}) {
  const {file,header,sheets,selected,preview,merged}=book;
  return <section className="repair-studio">
    <h2>Choose a worksheet</h2>
    <p>Only one sheet will be imported. Store identifiers as text. Excel may already have removed zeros or rounded numbers.</p>
    {merged && <p role="alert">Workbook contains merged cells. Only the top-left value is available.</p>}
    <div className="rs-bar">
      <label>Worksheet <select value={selected} onChange={e=>choose(file,e.target.value,header)}>{sheets.map(n=><option key={n}>{n}</option>)}</select></label>
      <label>Header row <select value={header} onChange={e=>choose(file,selected,Number(e.target.value))}>{Array.from({length:100},(_,i)=><option key={i}>{i+1}</option>)}</select></label>
      <button className="rs-primary" disabled={preview.length<2} onClick={()=>choose(file,selected,header,true)}>Import worksheet</button>
    </div>
    <p>{preview.length<2?"No data under this header.":"First 9 rows · up to 10 columns · 120 characters per cell"}</p>
    <div style={{overflow:"auto"}}><table><tbody>{preview.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j} style={{padding:8,fontWeight:i?400:700}}>{v}</td>)}</tr>)}</tbody></table></div>
  </section>;
}
const formats={CSV:FileText,XLSX:FileSpreadsheet,JSON:FileJson};
export function ExportPicker({id}:{id:string}) {
  const [format,set]=useState<keyof typeof formats>("CSV");
  const Icon=formats[format];
  return <><select aria-label="Export format" value={format} onChange={e=>set(e.target.value as keyof typeof formats)}>
    {Object.keys(formats).map(f=><option key={f}>{f}</option>)}
  </select><a className="button button-primary" href={exportUrl(id,format==="CSV"?"cleaned.csv":format==="JSON"?"cleaned.json":"cleaned.xlsx")}><Icon size={16}/>Download cleaned {format}</a></>;
}
