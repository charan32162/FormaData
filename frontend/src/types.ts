export type JsonRow = Record<string, string | number | null>;

export interface ColumnProfile {
  name: string;
  inferred_type: "text" | "number" | "date" | "empty" | string;
  missing_count: number;
  sample_values: string[];
}

export interface DatasetProfile {
  upload_id: string;
  filename: string;
  row_count: number;
  column_count: number;
  duplicate_rows: number;
  columns: ColumnProfile[];
  preview: JsonRow[];
}

export interface Mapping {
  target_field: string;
  source_column: string | null;
  confidence: number;
  explanation: string;
  suggested_transformation?: string | null;
  status: "suggested" | "unmapped";
}

export interface ProcessResult {
  process_id: string;
  schema_name: string;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  quality_score: number;
  missing_values: number;
  issue_count: number;
  issues: { row_number: number; field: string; message: string }[];
  original_preview: JsonRow[];
  cleaned_preview: JsonRow[];
  columns: string[];
  export_scope: "all_rows";
}
