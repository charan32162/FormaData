import type { DatasetProfile, Mapping } from "./types";

export const storageKey = "formadata.inventory.templates.v1";
export const maxBytes = 65536;
export interface Template {
  format: 1;
  schema: "product_inventory";
  version: 1;
  id: string;
  name: string;
  created: string;
  modified: string;
  columns: { header: string; type: string }[];
  mappings: { target: string; source: string; currency?: string }[];
}

function check(ok: unknown, message = "Invalid template structure."): asserts ok {
  if (!ok) throw new Error(message);
}

function keys(value: unknown, allowed: string[]) {
  check(value && typeof value === "object" && !Array.isArray(value));
  check(Object.keys(value as object).every(k => allowed.includes(k)), "Unexpected template property.");
}

function label(value: unknown, limit: number) {
  check(typeof value === "string" && value.length > 0 && value.length <= limit &&
    value.trim() === value && !/[\x00-\x1f\x7f]/.test(value), "Use a nonempty, single-line name or header.");
}

export function validate(t: Template): Template {
  keys(t, ["format","schema","version","id","name","created","modified","columns","mappings"]);
  check(t.format === 1 && t.schema === "product_inventory" && t.version === 1, "Unsupported schema or template version.");
  check(typeof t.id === "string" && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(t.id));
  label(t.name, 80);
  for (const time of [t.created, t.modified]) {
    check(typeof time === "string" && Number.isFinite(Date.parse(time)) && new Date(time).toISOString() === time);
  }
  check(t.modified >= t.created);
  check(Array.isArray(t.columns) && t.columns.length > 0 && t.columns.length <= 100);
  const available = new Set<string>();
  for (const column of t.columns) {
    keys(column, ["header","type"]);
    label(column.header, 255);
    check(!available.has(column.header) && ["text","number","date","empty"].includes(column.type));
    available.add(column.header);
  }
  const targets = new Set(["name","sku","price","stock","date"]);
  check(Array.isArray(t.mappings) && t.mappings.length <= 5);
  for (const m of t.mappings) {
    keys(m, ["target","source","currency"]);
    check(targets.delete(m.target) && available.delete(m.source), "Unknown or duplicate field assignment.");
    if ("currency" in m) check(m.target === "price" && typeof m.currency === "string" && available.delete(m.currency));
  }
  check(!targets.has("name"), "Product name is required.");
  check(new TextEncoder().encode(JSON.stringify(t)).length <= maxBytes, "Template exceeds 64 KiB.");
  return t;
}

export function parseTemplate(raw: string) {
  check(new TextEncoder().encode(raw).length <= maxBytes, "Template exceeds 64 KiB.");
  return validate(JSON.parse(raw));
}

export function library(raw: string | null): Template[] {
  const items = JSON.parse(raw ?? "[]");
  check(Array.isArray(items) && items.length <= 30, "Maximum 30 templates.");
  const ids = new Set(), names = new Set();
  for (const t of items) {
    validate(t);
    check(!ids.has(t.id) && !names.has(t.name.toLowerCase()), "Template ID or name already exists.");
    ids.add(t.id);
    names.add(t.name.toLowerCase());
  }
  return items;
}

export function snapshot(profile: DatasetProfile, mappings: Mapping[], name: string, prior?: Template): Template {
  check(!profile.duplicate_headers?.length, "Resolve duplicate headers in the CSV before saving.");
  const now = new Date().toISOString();
  return validate({
    format: 1, schema: "product_inventory", version: 1, id: prior?.id ?? crypto.randomUUID(),
    name: name.trim(), created: prior?.created ?? now, modified: now,
    columns: profile.columns.map(c => ({ header: c.name, type: c.inferred_type })),
    mappings: mappings.flatMap(m => m.source_column ? [{
      target: m.target_field, source: m.source_column,
      ...(m.currency_column ? { currency: m.currency_column } : {}),
    }] : []),
  });
}

export function compare(t: Template, profile: DatasetProfile, current: Mapping[]) {
  const before = new Map(t.columns.map(c => [c.header, c.type]));
  const after = new Map(profile.columns.map(c => [c.name, c.inferred_type]));
  const duplicates = new Set(profile.duplicate_headers);
  const missing = [...before.keys()].filter(h => !after.has(h));
  const added = [...after.keys()].filter(h => !before.has(h));
  const changed = [...before.keys()].filter(h => after.has(h) && before.get(h) !== after.get(h))
    .map(h => h + " (" + before.get(h) + " → " + after.get(h) + ")");
  const retained = [...before.keys()].filter(h => after.has(h));
  const reordered = [...after.keys()].filter(h => before.has(h)).some((h,i) => retained[i] !== h);
  const possible: string[] = [];
  const usable = (h: string) => after.has(h) && !duplicates.has(h);
  const issues: string[] = [];
  const mappings = current.map((m): Mapping => {
    const old = t.mappings.find(x => x.target === m.target_field);
    const candidates = m.candidates ?? [];
    const ambiguous = candidates.length > 1 || candidates.some(c =>
      c.requires_review && c.source_column === old?.source);
    let source = old && usable(old.source) && !ambiguous ? old.source : null;
    if (old && !source) {
      issues.push(old.target + " · choose again");
      for (const c of candidates) {
        if (missing.includes(old.source) && added.includes(c.source_column))
          possible.push(old.source + " → " + c.source_column);
      }
    }
    const currency = source && old?.currency && usable(old.currency) ? old.currency : undefined;
    if (old?.currency && !currency) {
      issues.push("Currency companion needs review");
      source = null;
    }
    return { ...m, source_column: source, currency_column: currency, confidence: 0,
      status: source ? "suggested" : old ? "needs_review" : "unmapped",
      suggested_transformation: null,
      explanation: source ? "Exact template header. Review before approving." :
        old ? "Check the previous source: " + old.source : "Excluded by template." };
  });
  const money = /currency|ccy|[$€₹£]|\b(?:USD|CAD|EUR|INR|GBP|AUD|JPY|CHF|NZD|HKD|CNY|SGD)\b/i;
  if ([...missing,...added,...changed].some(h => money.test(h))) issues.push("Currency header or type changed");
  const price = t.mappings.find(m => m.target === "price");
  if (price && after.has(price.source)) {
    // Examples are transient and may not align by row. Report disagreement, never infer a rate.
    const tokens = [price.source, ...profile.columns
      .filter(c => c.name === price.source || c.name === price.currency)
      .flatMap(c => c.sample_values.slice(0, 3))].join(" ").toUpperCase()
      .match(/USD|CAD|EUR|INR|GBP|AUD|JPY|CHF|NZD|HKD|CNY|SGD|€|₹/g) ?? [];
    const codes = new Set(tokens.map(unit => unit === "€" ? "EUR" : unit === "₹" ? "INR" : unit));
    if (codes.size > 1) issues.push("Mixed or conflicting currency evidence in this upload");
  }
  const rows: [string, string[]][] = [
    ["Missing", missing], ["Added", added], ["Type changed", changed], ["Duplicate", [...duplicates]],
    ["Possible rename", possible], ["Review", issues],
  ];
  return { mappings, reordered, rows: rows.filter(([,values]) => values.length) };
}
