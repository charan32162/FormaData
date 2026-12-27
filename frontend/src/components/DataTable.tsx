import { CheckCircle2, CircleAlert } from "lucide-react";
import type { JsonRow } from "../types";

interface Props {
  rows: JsonRow[];
  columns?: string[];
  issues?: { row_number: number; field: string; message: string }[];
}

function display(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === "" ? "—" : String(value);
}

export function DataTable({ rows, columns, issues }: Props) {
  const keys = columns ?? Object.keys(rows[0] ?? {});
  const issueRows = new Set(issues?.map((issue) => issue.row_number - 1));
  if (!rows.length) {
    return <div className="empty-table">Nothing to preview yet.</div>;
  }
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Scrollable data preview">
      <table className="data-table">
        <thead><tr><th className="row-index">#</th>{keys.map((key) => <th key={key}>{key}</th>)}<th>Status</th></tr></thead>
        <tbody>
          {rows.map((row, index) => {
            const invalid = issueRows.has(index);
            return (
              <tr key={index}>
                <td className="row-index">{index + 1}</td>
                {keys.map((key) => <td key={key} title={display(row[key])}>{display(row[key])}</td>)}
                <td>{issues === undefined ? "Unchecked" : <span className={invalid ? "row-status status-warning" : "row-status status-good"}>{invalid ? <CircleAlert size={13} /> : <CheckCircle2 size={13} />}{invalid ? "Review" : "Valid"}</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
