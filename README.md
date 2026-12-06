# FormaData

FormaData turns inconsistent product spreadsheets into a standardized, validated CSV. AI can **suggest** column mappings, deterministic Python **executes** the cleaning rules, validation **verifies** every row, and a person **approves** the mappings before data changes.

## What works in this MVP

- Upload and profile UTF-8/UTF-8-BOM/Windows-1252 CSVs, with delimiter sniffing, duplicate-header disambiguation, a 10 MiB/100,000-row/100-column bound, and a small preview.
- Map source columns to a predefined Product Inventory schema (`name`, `sku`, `price`, `stock`, `date`), with mock suggestions by default or an optional OpenAI-compatible provider.
- Review and change every mapping before processing; see suggestion explanations/confidence, retry an unavailable provider, and leave fields unmapped as needed. A product name source is required.
- Deterministically trim text, parse conventional US and European numeric formats, normalize dates, and validate required names, non-negative prices, and whole-number stock.
- Ambiguous numbers with a single separator and exactly three trailing digits (for example `1,234`) are quarantined instead of guessed; malformed values are also quarantined with their original value, row, column, target, reason, and explanation.
- Review original and cleaned previews, quality metrics, row-level issues, and download the cleaned CSV, validation report, or complete quarantine CSV/JSON.
- Neutralize formula-like exported strings; rows stay in the cleaned export and rejected original values remain available in quarantine.
- Responsive dashboard and guided upload → mapping → results workflow.

The MVP uses short-lived in-memory sessions rather than a database. Source data and reports are automatically discarded after 30 minutes or process restart. There is no login, processing history, custom-schema editor, or deployed hosted service yet.

## Architecture

```text
frontend/ (React + TypeScript + Vite + Tailwind CSS)
    └── typed API client ──> backend/app/main.py (FastAPI routes)
                                  ├── schemas.py (Pydantic contracts)
                                  ├── services/csv_service.py (bounded CSV parse/profile)
                                  ├── services/mapping.py (provider adapter + output checks)
                                  ├── services/transform.py (deterministic cleaning + validation)
                                  └── store.py (short-lived in-memory sessions)
```

The AI provider gets column names, inferred types, and at most three short, heuristically masked sample values per column inside a clearly delimited untrusted-data block. The full uploaded file and full rows are not sent, but sample masking is not guaranteed anonymization. Do not send sensitive data to a remote provider unless its handling terms are acceptable. AI suggestions are locally validated; an invalid response gets at most one repair request, then falls back to human review. The provider cannot provide executable code or control transformations. The default mock provider makes local development work without an API key; the optional `openai` provider uses an OpenAI-compatible chat-completions API.

```mermaid
flowchart LR
  Browser[React + TypeScript UI] --> API[FastAPI]
  API --> CSV[Bounded CSV profiling]
  API --> Mapping[Mock or optional remote mapping adapter]
  Mapping --> Human[Human mapping review]
  Human --> Python[Deterministic pandas/Python cleaning]
  Python --> Validate[Validation and quarantine]
  Validate --> Exports[Clean CSV and reports]
  Exports --> Browser
```

```mermaid
flowchart TD
  Upload[Upload and profile] --> Suggest[Suggest mappings]
  Suggest --> Review[Human reviews or edits mappings]
  Review --> Approve[Approve mapping]
  Approve --> Clean[Clean and validate]
  Clean --> Accepted[Accepted rows]
  Clean --> Quarantine[Quarantined values with original source]
  Accepted --> Output[All rows retained in cleaned CSV]
  Quarantine --> Output
```

The row-accounting invariant is `total_rows = processed_rows = exported_rows = accepted_rows + quarantined_rows`. A row with any invalid mapped field is counted as quarantined once, while `quarantine_count` counts individual rejected values. The cleaned CSV retains every row with rejected target cells blank; the original values are recoverable from the quarantine report. Duplicate rows are reported in profiling and are never silently removed.

## Windows development setup

Use Python 3.11 or newer, Node.js 20 or newer, and two PowerShell terminals from the repository root.

**Terminal 1 — backend**

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate again. The API is at `http://localhost:8000`; interactive API docs are at `http://localhost:8000/docs`.

**Terminal 2 — frontend**

```powershell
Set-Location frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Open the Vite URL printed in the terminal (normally `http://localhost:5173`). Keep both terminals running. The frontend calls the backend at `http://localhost:8000` by default; set `VITE_API_URL` in `frontend/.env.local` to override it.

### Environment variables and optional API key

The app defaults to local, deterministic mock suggestions. To enable the optional OpenAI-compatible provider, set `AI_PROVIDER=openai` and `AI_API_KEY` in `backend/.env`, then restart the backend. `AI_BASE_URL` (default `https://api.openai.com/v1`), `AI_MODEL`, and `AI_TIMEOUT_SECONDS` (default 30; allowed range 0–120 seconds) can be configured. Keep the key only in the backend environment; it is not returned to the frontend or written to application logs. Requests send column names, inferred types, and up to three masked examples per column to the configured provider—not the full file or full rows. Masking is heuristic, not anonymization. Avoid sensitive data unless remote processing is acceptable. Do not commit `.env` files. If provider output cannot be repaired once, affected mapping fields are marked for human review; network/provider failures leave manual mapping available.

### Limits and assumptions

- Uploads are limited to 10 MiB, 100,000 data rows, 100 columns, and 255 printable filename characters; only `.csv` filenames are accepted.
- A file is parsed in memory, retained only for the session, and subject to a 30-minute TTL; the process keeps at most 10 upload sessions and 10 processed results. This is a local MVP, not a multi-worker or production storage design.
- Only the Product Inventory schema is available; unmapped output fields remain empty. A product name source is required to process.
- Supported operations are a closed set of deterministic Python functions (`trim_whitespace`, `parse_numeric`, and `parse_date` for the currently mapped fields); arbitrary code and expressions are never executed.
- Numeric parsing uses explicit separators: with both comma and period, the rightmost separator is decimal and the other must group thousands correctly; with one separator and one or two trailing digits, that separator is decimal; one separator followed by three digits is ambiguous and quarantined. Currency symbols and grouped spaces are supported where the format is valid.
- Dates are normalized as ISO `YYYY-MM-DD`; common ambiguous slash/dot/hyphen dates where both day and month could be valid are quarantined instead of guessed.
- The quality score is a completeness indicator over mapped target fields; it is not a guarantee of business correctness. Mapping coverage, accepted rows, quarantined rows, missing values, and validation issues are reported separately.
- CSV formula protection prefixes strings beginning with spreadsheet formula markers after whitespace/control characters. Test exports in your target spreadsheet software before operational use.
- Sample masking is heuristic, not anonymization: it can miss PII and can also mask innocent phone-/ID-shaped values. Column names and unmasked examples still leave the application when a remote provider is enabled.
- The mock provider uses column-name heuristics. The golden evaluation uses six synthetic supplier CSV fixtures and representative first-row expected outputs; its mock score is not a real-model quality claim.
- This unauthenticated service has no user isolation, per-IP rate limiting, production request timeout policy, or deployment hardening. Do not expose it directly to the public internet.
- There is no deployment configured. The backend can be hosted as a FastAPI ASGI service and the built frontend as static assets; deployment credentials and production infrastructure are intentionally not part of this MVP.

### Not built in this MVP

- Database persistence, processing history, or durable sessions.
- Authentication, authorization, organizations, or multi-user isolation.
- Custom schemas, arbitrary transformation scripts, or AI-generated executable code.
- Large-file streaming, background jobs, distributed processing, or cloud object storage.
- Real-provider quality claims, provider-specific model guarantees, or automated provider retries.
- Production deployment, monitoring/alerting, backups, or enterprise security controls.
- Hosted demo or product screenshots.

### Quarantine and privacy

Each rejected or ambiguous mapped value is retained in a structured quarantine entry with its original data-row number, source column, raw value, target field, stable reason code, explanation, processing stage, and severity. The cleaned CSV contains every row, with rejected target cells empty; use the quarantine CSV or JSON to recover the original rejected values. The response preview shows a bounded list, while downloads contain the full report.

With the mock provider, no remote request is made. With a remote provider enabled, column names, inferred types, and up to three short masked samples per column may be sent. Full rows and the uploaded file are not sent. Pattern masking may miss sensitive information; this is a disclosure of what is sent, not a promise of anonymization.

## Verification

From the repository root:

```powershell
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -m pytest backend/tests -q
python backend/eval/run_eval.py
python backend/scripts/benchmark_pipeline.py
Push-Location frontend
npm ci
npm run build
Pop-Location
```

The backend tests cover bounded ingestion, encodings/delimiters, locale parsing, quarantine recovery, provider failures/repair, transformations, exports, row accounting, and formula safety. The frontend build runs TypeScript checks before producing Vite assets.

Final verification in this worktree ran **74 backend tests** and completed `npm run build`; the original baseline recorded for the pass was **65 backend tests** with a successful frontend build. A browser-driven workflow against the local frontend and backend uploaded a supplier CSV, reviewed the low-confidence typo mapping, processed both rows, and checked the cleaned CSV, quarantine CSV, and validation report. One row remained accepted and one quarantined, with the ambiguous price, negative stock, and ambiguous date preserved as three quarantine entries. Unsupported, empty, malformed, and oversized uploads were also rejected. No unexpected browser console errors or failed requests occurred; the browser canvas checks are not a configured automated Playwright suite.

### Golden evaluation

The evaluation loads six independently authored supplier CSVs and expected mappings/transformed examples. It profiles each dataset, generates and validates mappings, runs the deterministic transformation pipeline, compares actual predictions, and reports mapping accuracy, exact dataset accuracy, representative transformation correctness, mapping human-review flags, quarantine counts, and failed cases. Evaluation completion is independent of model score: a measured miss is reported as a metric and does not make the runner's command fail. Offline mode uses only the local mock adapter: it makes no network requests and sends no data to an LLM.

Latest offline mock run: **30/30 mapping fields**, **6/6 exact dataset mappings**, and **30/30 representative transformed fields**. A one-character misspelling is suggested at low confidence and remains explicitly marked for human review; the ambiguous `1,234` value is still quarantined. No field or dataset failures were recorded. This six-dataset synthetic result is a smoke check, not a general accuracy claim.

```powershell
python backend/eval/run_eval.py
```

To deliberately evaluate against the configured remote provider, run `python backend/eval/run_eval.py --provider real`. Real evaluation is not run by tests. If `AI_API_KEY` is missing, the runner reports that it was not performed. Mock and real results are labeled separately; mock results are not a measure of real-model performance.

### Sample demo and measured performance

The upload workspace offers `demo/product_inventory_messy.csv` as a downloadable sample. It has five supplier-style rows, extra notes, multiple price representations, a missing stock value, an ambiguous date, and malformed/negative values. The file is input-only; it does not preload fake processing results. Follow [the demo guide](docs/demo-guide.md) for the expected review and quarantine behavior.

Run `python backend/scripts/benchmark_pipeline.py` to measure CSV profiling, cleaning/validation, and CSV serialization at 1,000, 10,000, and 100,000 rows on the current machine. Results are observational single-run timings, not CI thresholds or production capacity promises. Peak memory is not measured; Python allocation tracing alone would not represent total pandas/native process memory.

One measurement run in this Windows worktree:

| Rows | Input | Profile | Clean + validate | CSV export |
|---:|---:|---:|---:|---:|
| 1,000 | 30.9 KB | 0.120 s | 0.014 s | 0.012 s |
| 10,000 | 318.9 KB | 0.913 s | 0.116 s | 0.089 s |
| 100,000 | 3.29 MB | 8.881 s | 0.826 s | 0.668 s |

These are single-run observations on the current machine, not portable benchmarks. Profiling dominates at the largest size; peak process memory was not measured.

### Deployment readiness

The application health check is `GET /api/health`, and the frontend production build has been verified, but FormaData has not been deployed or verified under production operations. `CORS_ORIGINS` is a comma-separated origin allowlist (default `http://localhost:5173`); set it to the exact hosted UI origin. Before public exposure, add TLS/reverse-proxy body-size and timeout limits, authentication and user isolation, durable storage and retention controls, rate limiting, monitoring/alerts, backup/recovery, and deployment-secret management. Keep the provider key in backend-only secret configuration. See [security notes](docs/security.md) and [architecture](docs/architecture.md). FormaData is a local MVP, not production-ready.

### Interview notes

- **Why build FormaData?** Supplier spreadsheets often use inconsistent names, number formats, missing cells, and date conventions; the app makes normalization reviewable rather than silently accepting guesses.
- **Why use AI for mapping?** Column labels are irregular and ambiguous. A provider can propose likely mappings, but a person confirms them before transformations run.
- **Why deterministic Python?** A closed, tested set of operations makes processing repeatable and prevents provider output from executing as code.
- **How are provider responses checked?** Pydantic validates structure and confidence; the application checks known fields, sources, uniqueness, allowed operations, and a bounded repair path.
- **How are CSVs processed?** Pandas profiles and holds the bounded dataset in memory; explicit Python parsing and validation rules normalize supported fields.
- **How does quarantine work?** Invalid output fields are blanked, source rows remain in the cleaned export, and a separate report retains rejected raw values and reason codes.
- **How is the golden evaluation used?** Six small synthetic CSVs with independently authored expected mappings/representative output compare actual mock predictions and transformation results. It is a smoke check, not a real-world accuracy estimate.
- **What are the security boundaries?** Upload/resource bounds, strict mapping allowlists, deterministic code execution, generic API errors, and formula-safe CSV exports are implemented; heuristic prompt masking and the lack of authentication/isolation remain limitations.
- **What is missing?** Production deployment, durable/multi-user sessions, authentication, rate limiting/monitoring, external security testing, browser E2E, and real-provider evaluation.

## Project notes

- [Architecture decisions](docs/decisions.md) — recorded trade-offs and operating boundaries.
- [Architecture](docs/architecture.md) — data flow, trust boundaries, accounting, and deployment shape.
- [Demo guide](docs/demo-guide.md) — sample data, workflow, and expected results.
- [Security notes](docs/security.md) — implemented safeguards and remaining risks.
- [Development progress](DEVELOPMENT_PROGRESS.md) — implemented scope, phase status, known limitations, and next steps.
- [Changelog](CHANGELOG.md) — user-facing changes.

## License

No license has been selected yet. Add one before distributing or accepting contributions.

## Screenshots

Screenshots are not included yet; add representative dashboard, mapping-review, and results/quarantine views here when available.
