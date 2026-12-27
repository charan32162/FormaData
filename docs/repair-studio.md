# Interactive Data Repair Studio

[Desktop review](images/repair-desktop.png) · [Mobile review](images/repair-mobile.png) · [Synthetic inventory](../demo/repair-studio.csv)

## Try a repair

1. Start a new data job with `demo/repair-studio.csv`. Review all five mappings, including Price USD and Record Date. Approve and clean.
2. Six records produce nine issues across four rows. Search for a row or filter by source, error or resolution. The original entries remain visible after repair. Pages contain six entries and read the full quarantine.
3. On row 2, choose **Use 40.50** for `4O.50`. For the demo, assume the supplier confirms Desk lamp, stock 6 and 3 April 2026. Enter those values and use `2026-04-03`. These are manual decisions. Try a negative stock value to see the server reject it.
4. Preview the four edits. Change stock to 7 for the automated example and preview again. Confirm **Apply corrections**. Download the corrected CSV and the CSV or JSON audit. Remaining quarantined values stay blank in the all-row cleaned export. Use the quarantine download for evidence.
5. Open version history and restore version 1. The restored state is version 3. Existing version URLs retain their own contents until expiration.

| Metric | Original | Applied | Restored |
|---|---:|---:|---:|
| Accepted rows | 2 | 3 | 2 |
| Affected rows | 4 | 3 | 4 |
| Remaining issues | 9 | 5 | 9 |
| Filled mapped cells | 21/30 | 25/30 | 21/30 |
| Mapped completeness | 70% | 83% | 70% |

## Architecture and lifecycle

The results screen mounts `RepairStudio` keyed by processing ID. Its local reducer holds string drafts across search and pagination, with up to 80 undo steps. Reset removes one draft, undo and redo move between snapshots, and discard clears the stack. Editing invalidates preview. Drafts have no persistent storage. Navigating away may discard drafts.

The process endpoint retains the approved plan with its original cleaned result. Smart mapping and template reuse still require approval. The repair router uses typed contracts in `app/repair_models.py`. The service indexes cells by one-based parsed data row (excluding the header), source column and target. Sorting or filtering the display does not renumber rows. Only original, still unresolved quarantine keys are eligible.

A revision stores a sparse cumulative map of raw replacements, resolved keys, metadata and its audit delta. The original upload and original result stay unchanged. During processing only edited row tuples become mutable lists. The existing deterministic transform rebuilds output and validation metrics. Preview and apply independently run this transform. A batch with a rejected change or new issue cannot publish. Fixing a linked price or currency can clear two issues with one correction. Acceptance requires zero blocking errors on that row. Completeness is the rounded percentage of non-null mapped output cells, independent of issue count.

A preview token binds the exact ordered edits and reasons to the latest version. Only one pending preview per processing chain is kept. On publish, a session lock rechecks expiry, latest ID and token after validation. Two concurrent requests may both compute, but only one can publish. Restore also checks the head and appends a child using a previous overlay. It records reversal deltas, including restorations to empty values. The initial version and up to 20 subsequent actions share the existing lifetime. The next write returns 409 at capacity. Reprocessing the upload starts a separate chain.

## Validation and suggestions

Only explicit review can turn a suggestion into a draft. Rules recognize digit-like O/o/I/l among digits, spaces near decimal separators, explicit USD/EUR/GBP/INR codes with a colon and year-first dates with extra spaces. The numeric parser and calendar parser screen proposals. Each includes original, proposal, reason, evidence and `requires_review`. No rule fills missing names, reverses signs, chooses an ambiguous month/day, guesses monetary units or converts currencies. Users must verify business meaning. Existing optional remote mapping is separate. Repairs never call a provider.

The validator keeps decimal and integer precision, rejects fractional or negative inventory and conflicting currency evidence, and checks dates. JSON keeps text exactly. CSV exports use the existing formula guard, including for reasons and original text. Spreadsheet software can still infer numeric types. Import as text for exact lexical values.

## HTTP contracts

All paths below follow `/api/repairs/{version}/`. Version is a processing UUID. Use the returned `process_id` for subsequent calls. OpenAPI exposes field types.

| Method and path | Input and result |
|---|---|
| GET `issues` | `offset` ≥ 0, `limit` 1–100 (default 20), `search`, `column`, `error` and `status` (all, remaining, resolved). Returns total, column and error options, original entries with corrected text, resolution and optional suggestion. |
| GET `versions` | Ordered IDs, parent, upload ID, restored-from ID, UTC time, accepted rows, remaining issues and completeness. |
| GET `result` | Standard process response for the selected version, including bounded previews. |
| POST `preview` | Send edits. Returns proposed, valid, rejected, accepted_gain, remaining, before, projected, errors, introduced and a nullable preview_id. |
| POST `apply` | Same edits plus `preview_id` and boolean `approved: true`. Returns a new process response. |
| POST `restore` | Earlier `version` in this chain and `approved: true`. Returns a new process response. |
| GET `report.csv` or `report.json` | All deltas through the requested version. Each carries row, source, target, previous, value, reason, status (validated or restored), version and timestamp. |

Example preview payload

```json
{"edits":[{"row":2,"source":"Price USD","target":"price","value":"40.50","reason":"Verified on invoice"}]}
```

POST requires Content-Length at most 256 KiB. Supply 1–100 distinct cells, string values up to 1,024 characters and optional reasons up to 255. Unknown/expired IDs return 404, stale heads or previews and capacity conflicts 409, unknown or excessive lengths 413 and malformed references or approval 422. A syntactically valid edit that fails business validation returns a preview with errors. Existing `/api/exports/{process_id}/` routes accept revision IDs for cleaned.csv, validation.json, quarantine.csv and quarantine.json.

## Local performance and limits

Run `python backend/scripts/benchmark_repairs.py` in the backend environment with `AI_PROVIDER=mock`. One Windows TestClient run, milliseconds per operation, four mapped columns, repeated values, 1% malformed stock, one corrected cell. Includes request and response handling. Excludes upload and initial processing. Assertions verify the issue count and accepted-row changes.

| Rows | Browse first page | Preview | Apply | Restore original |
|---:|---:|---:|---:|---:|
| 1,000 | 32.2 | 23.2 | 29.9 | 15.4 |
| 10,000 | 15.0 | 89.4 | 96.9 | 15.7 |
| 100,000 | 14.1 | 868.4 | 787.2 | 14.0 |

Cumulative peak working set was 175.4 MiB including interpreter, libraries, test data and all three runs. This synthetic sample has cache-friendly repeated values and includes cold-start noise. It gives no production latency guarantee. Browsing scans quarantine. Nonempty overlays require a full transient output and validation pass, including on download or restore. Restoring the original reuses the stored result. Concurrent operations, many invalid cells and high-cardinality values can raise memory use considerably.

Corrections are temporary in one process. Both upload and result must survive eviction (10 uploads and 10 processing roots maximum, default TTL 30 minutes, no renewal). Restart loses history. There is no account isolation. Treat URLs as sensitive and keep this workspace private. Audit files contain supplier data. Resolved cells require restoration before editing again. A second preview supersedes the first.

## Verification and interview questions

From `frontend` run `npm run test:unit` for the reducer without servers, then `npm run test:e2e` for the browser and existing template tests. Set `REPAIR_SHOTS` to an existing absolute output directory to capture both views. From the repository root run `python -m pytest backend/tests/test_repairs.py` with `PYTHONPATH=backend`.

1. **Why keep overlays?** They preserve original evidence and avoid storing a complete table for every version.
2. **Why revalidate on apply?** The server checks the exact request and current head even if a client bypasses the UI.
3. **Why can completeness improve without more accepted rows?** Another error may still block the same row.
4. **How are retries safe?** A successful write advances the head atomically. A replay against the old ID gets a conflict.
5. **Why keep numbers as strings in drafts?** JavaScript numbers can round large integers. The backend parses the text using exact numeric types.

## Integration review

The original Git inventory comprised 12 modified and 15 new files (27 total). The integration review added an eviction regression and a browser check for template reuse after repair within those files. The original 211 tests plus these two checks give 213 distinct cases. All versioned downloads, including the original, require a live upload and processing root. Reapplying a template clears the current results and requires approval before reprocessing the original upload.
