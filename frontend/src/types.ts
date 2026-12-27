export type JsonRow = Record<string, string | number | null>;

export interface ColumnProfile {
  name: string;
  inferred_type: "text" | "number" | "date" | "empty" | string;
  missing_count: number;
  sample_values: string[];
}

export interface DatasetProfile {
  remote_available: boolean;
  duplicate_headers?: string[];
  skipped_blank_records: number;
  upload_id: string;
  filename: string;
  row_count: number;
  column_count: number;
  duplicate_rows: number;
  columns: ColumnProfile[];
  preview: JsonRow[];
}

export interface Mapping {
  candidates?: {
    source_column: string;
    method: string;
    score: number;
    explanation: string;
    warnings: string[];
    requires_review: boolean;
  }[];
  currency_column?: string;
  target_field: string;
  source_column: string | null;
  confidence: number;
  explanation: string;
  suggested_transformation?: string | null;
  status: "suggested" | "unmapped" | "needs_review";
}

export interface QuarantineEntry {
  row_number: number;
  source_column: string;
  raw_value: string | null;
  target_field: string | null;
  reason_code: string;
  explanation: string;
  processing_stage: string;
  severity: "warning" | "error";
}

export interface ProcessResult {
  process_id: string;
  schema_name: string;
  total_rows: number;
  processed_rows: number;
  exported_rows: number;
  valid_rows: number;
  accepted_rows: number;
  invalid_rows: number;
  quarantined_rows: number;
  quality_score: number;
  missing_values: number;
  issue_count: number;
  quarantine_count: number;
  mapping_coverage: number;
  issues: { row_number: number; field: string; message: string }[];
  quarantine: QuarantineEntry[];
  original_preview: JsonRow[];
  cleaned_preview: Record<string, string | null>[];
  currency_warnings: string[];
  columns: string[];
  export_scope: "all_rows";
}
