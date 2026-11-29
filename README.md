# FormaData

FormaData turns inconsistent product spreadsheets into a standardized, validated CSV. AI can **suggest** column mappings, deterministic Python **executes** the cleaning rules, validation **verifies** every row, and a person **approves** the mappings before data changes.

## What works in this MVP

- Upload and profile UTF-8/UTF-8-BOM/Windows-1252 CSVs, with delimiter sniffing, duplicate-header disambiguation, a 10 MiB/100,000-row/100-column bound, and a small preview.
- Map source columns to a predefined Product Inventory schema (`product_name`, `price`, `stock`, `date`), with mock suggestions by default or an optional OpenAI-compatible provider.
- Review and change every mapping before processing; see suggestion explanations/confidence, retry an unavailable provider, and leave fields unmapped as needed. A product name source is required.
- Deterministically trim text, normalize missing values, parse currency/numbers/dates, validate required values, non-negative prices, whole-number stock, and dates.
- Review original and cleaned previews, quality metrics, row-level issues, and download the complete cleaned CSV plus a JSON validation report.
- Neutralize formula-like exported strings; invalid rows remain included and are not silently dropped.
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

The AI provider gets column names, inferred types, and at most three short, masked sample values per column inside a clearly delimited untrusted-data block. It never receives complete rows or the uploaded file. Email addresses, likely phone numbers, and ID-like values are masked, but the heuristic is not a guarantee of anonymization. It cannot provide executable code or control transformations. The default mock provider makes local development work without an API key; the optional `openai` provider uses an OpenAI-compatible chat-completions API and strict local Pydantic/uniqueness/column validation.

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

### Optional AI provider

The app defaults to local, deterministic mock suggestions. To enable the optional OpenAI-compatible provider, set `AI_PROVIDER=openai`, `AI_API_KEY`, and optionally `AI_BASE_URL` / `AI_MODEL` in `backend/.env`, then restart the backend. Requests send column names, inferred types, and a few masked samples to the configured remote API. Do not enable this for sensitive files unless remote data processing is acceptable. Do not commit `.env` files. If the provider is unavailable or returns invalid data, manual mapping remains available and suggestions can be retried.

### Limits and assumptions

- Uploads are limited to 10 MiB, 100,000 data rows, 100 columns, and 255 printable filename characters; only `.csv` filenames are accepted.
- A file is parsed in memory, retained only for the session, and subject to a 30-minute TTL; the process keeps at most 10 upload sessions and 10 processed results. This is a local MVP, not a multi-worker or production storage design.
- Only the Product Inventory schema is available; unmapped output fields remain empty. A product name source is required to process.
- Dates are normalized as ISO `YYYY-MM-DD`; locale-ambiguous date strings cannot always be interpreted correctly and should be checked in the preview/report.
- The quality score is the percentage of non-missing values across the four target fields; it is not a guarantee of business correctness.
- CSV formula protection prefixes strings beginning with spreadsheet formula markers after whitespace/control characters. Test exports in your target spreadsheet software before operational use.
- Sample masking is heuristic, not anonymization: it can miss PII and can also mask innocent phone-/ID-shaped values. Column names and unmasked examples still leave the application when a remote provider is enabled.
- The mock provider uses column-name heuristics. The golden evaluation is small and offline, and does not measure a real model's quality.
- This unauthenticated service has no user isolation, per-IP rate limiting, production request timeout policy, or deployment hardening. Do not expose it directly to the public internet.
- There is no deployment configured. The backend can be hosted as a FastAPI ASGI service and the built frontend as static assets; deployment credentials and production infrastructure are intentionally not part of this MVP.

### Not built in this MVP

- Database persistence, processing history, or durable sessions.
- Authentication, authorization, organizations, or multi-user isolation.
- Custom schemas, arbitrary transformation scripts, or AI-generated executable code.
- Large-file streaming, background jobs, distributed processing, or cloud object storage.
- Real-provider quality claims, provider-specific model guarantees, or automated provider retries.
- Production deployment, monitoring/alerting, backups, or enterprise security controls.
- Interview-preparation packet, hosted demo, or product screenshots.

## Verification

From the repository root:

```powershell
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -m pytest backend/tests -q
python backend/scripts/evaluate_mappings.py
Push-Location frontend
npm ci
npm run build
Pop-Location
```

The backend tests cover upload/profile behavior (including duplicate headers and a larger in-limit CSV), valid and invalid AI responses, provider failure, mapping constraints, deterministic transformations, invalid rows, exports, and formula safety. The frontend build runs TypeScript checks before producing Vite assets.

### Offline mapping evaluation

The golden set checks expected field mappings for common vendor labels, an unrelated/unmapped export, and ambiguous duplicate candidates. It runs only the local mock adapter: it makes no network requests and sends no data to an LLM.

```powershell
python backend/scripts/evaluate_mappings.py
```

The script reports field accuracy, exact-case accuracy, mapping precision, and mapping recall; it exits nonzero if field accuracy falls below 90%. The optional real provider is not part of this offline score and requires explicitly configured credentials.

## Project notes

- [Architecture decisions](docs/DECISIONS.md) — recorded trade-offs and operating boundaries.
- [Development progress](DEVELOPMENT_PROGRESS.md) — implemented scope, phase status, known limitations, and next steps.
- [Changelog](CHANGELOG.md) — user-facing changes.

## License

No license has been selected yet. Add one before distributing or accepting contributions.
