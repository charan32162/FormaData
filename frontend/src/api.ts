import type { DatasetProfile, Mapping, ProcessResult } from "./types";

export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export function exampleCsvUrl(): string {
  return `${API_URL}/api/examples/supplier.csv`;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error("Can't reach FormaData's API. Check that the backend is running.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new Error(detail || `Request failed (${response.status}). Please try again.`);
  }
  return response.json() as Promise<T>;
}

export async function uploadCsv(file: File, query = ""): Promise<DatasetProfile> {
  const form = new FormData();
  form.append("file", file);
  return request<DatasetProfile>("/api/uploads"+query, { method: "POST", body: form });
}

export async function suggestMappings(uploadId: string, allowRemote = false): Promise<{ mappings: Mapping[]; provider: string; note: string }> {
  return request("/api/mappings/suggest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, allow_remote: allowRemote }),
  });
}

export async function processCsv(uploadId: string, mappings: Mapping[]): Promise<ProcessResult> {
  return request("/api/process", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      upload_id: uploadId,
      mappings: mappings.filter((m) => m.source_column).map(({ target_field, source_column, currency_column }) => ({
        target_field,
        source_column,
        currency_column,
        approved: true,
      })),
    }),
  });
}

export function exportUrl(
  processId: string,
  kind: "cleaned.xlsx" | "cleaned.json" | "cleaned.csv" | "validation.json" | "quarantine.json" | "quarantine.csv",
): string {
  return `${API_URL}/api/exports/${processId}/${kind}`;
}
