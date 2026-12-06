# FormaData architecture

FormaData is a local-first, single-process MVP for preparing supplier inventory CSVs. The browser uploads a bounded file to FastAPI; Python retains a temporary copy in process memory, profiles it, obtains mapping suggestions, and applies only human-approved deterministic operations.

```mermaid
flowchart LR
  User[Human reviewer] --> UI[React + TypeScript UI]
  UI --> API[FastAPI API]
  API --> CSV[Bounded CSV parser and profiler]
  CSV --> Store[(Short-lived in-memory sessions)]
  API --> Provider[Mapping provider adapter]
  Provider --> Mock[Offline mock provider]
  Provider -. optional metadata and masked samples .-> LLM[OpenAI-compatible endpoint]
  API --> Review[Validated mapping suggestions]
  Review --> User
  User --> Approved[ApprovedMapping request]
  Approved --> Transform[Deterministic pandas/Python cleaning]
  Transform --> Validate[Validation and quarantine]
  Validate --> Exports[Clean CSV, report JSON, quarantine CSV/JSON]
  Exports --> UI
```

```mermaid
flowchart TD
  A[Upload CSV] --> B[Validate extension, bytes, rows, columns, encoding, delimiters]
  B --> C[Profile columns and bounded preview]
  C --> D[Suggest one-to-one mappings]
  D --> E[Validate response and allow one repair]
  E --> F[Human reviews and edits source columns]
  F --> G[Approve mapping]
  G --> H[Apply closed deterministic operations]
  H --> I[Validate required name, numeric fields, and dates]
  I --> J{Any row with rejected fields?}
  J -->|No| K[Accepted row]
  J -->|Yes| L[Quarantined row with source value and reason]
  K --> M[All rows retained in cleaned CSV]
  L --> M
  L --> N[Quarantine and validation reports]
```

## Trust boundaries and data flow

- The frontend sends CSV bytes only to the configured FormaData backend.
- The default mock provider is local and offline. The optional remote adapter can receive source column names, inferred types, and up to three short pattern-masked sample values per column. It never receives the file or full rows. Masking is heuristic and not anonymization.
- Provider responses are parsed and validated against Pydantic contracts, known source/target columns, uniqueness constraints, and a field-specific operation allowlist. One bounded repair is attempted; valid independent suggestions are retained and unresolved fields require review.
- `ApprovedMapping` records explicit human approval. The transformation layer does not accept or execute code from a provider.
- Invalid values are blanked in cleaned target cells and preserved as structured quarantine entries with original data row number, source column, raw value, target, reason code, explanation, stage, and severity. CSV exports neutralize formula-like string values.

## Row accounting

The unit of accounting is a parsed data row; completely blank physical CSV lines are ignored by the parser. A row is **quarantined** once if any mapped cell in it has a cleaning or validation issue, even if it has multiple quarantined values. The response separately reports the number of rejected values as `quarantine_count`. The invariant is:

`total_rows = processed_rows = exported_rows = accepted_rows + quarantined_rows`

`valid_rows` aliases accepted rows and `invalid_rows` aliases quarantined rows for compatibility. The cleaned CSV contains every row and leaves rejected target cells empty; original values are only recovered through quarantine. Duplicate rows are counted during profiling but never silently removed.

## Runtime shape and limits

Sessions are in-memory, bounded, and expire after 30 minutes. At most ten uploads and ten processed results are retained per process. A process restart clears them, and separate workers do not share state. Upload defaults are 10 MiB, 100,000 rows, 100 columns, and 255 printable filename characters. These limits are application checks; an internet-facing deployment must also configure body-size and timeout limits at its proxy/server boundary.

The API is a FastAPI ASGI process, the UI is a Vite-built static SPA, and the session store is not a production persistence layer. A plausible later deployment would put a TLS reverse proxy in front of a single FastAPI service and static frontend, keep provider credentials in server-side secret storage, and add authentication, per-user isolation, durable storage, rate limiting, monitoring, retention controls, and backup/recovery before accepting real customer data. No deployment has been performed.

## Local commands

From the repository root in PowerShell, use two terminals:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

```powershell
Set-Location frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```
