# FormaData

[Data Repair Studio](docs/repair-studio.md) · Upload the [sample inventory](demo/repair-studio.csv), approve mappings, preview corrections and restore earlier versions. Run `npm run test:unit` from `frontend` for draft tests.

[Reusable mapping templates and three-week schema drift demo](docs/templates.md)

[Explainable mapping, score rules and frozen comparison](docs/smart-mapping.md) · Expand alternatives during mapping review to choose among competing columns.

FormaData converts supplier CSVs into a reviewed inventory dataset. A local matcher suggests columns, a person approves the selection, and Python applies fixed rules. Every parsed row stays in the standardized CSV. Rejected cells remain recoverable with their raw values and reasons.

**Local development workspace.** Run one backend process on loopback. There is no login, user isolation or public deployment. Keep the source file and download results before leaving the session. No paid key is required.

## Optional PostgreSQL foundation

The existing CSV workflow still runs in memory and works without PostgreSQL. B1 adds an internal metadata repository, Alembic migration and a Docker Compose development environment. The API does not save uploads or create users automatically. The separate database tests exercise persistence with synthetic data.

- [Environment and Compose startup](docs/environment.md)
- [Database design and Mermaid ER diagram](docs/database-design.md)
- [Migrations and isolated PostgreSQL tests](docs/migrations.md)

`GET /api/health` checks application liveness. `GET /api/ready` reports database `disabled` in memory-only mode, `ready` for the configured current schema, or HTTP 503 when a configured database cannot serve the schema.

## Run locally on Windows

Use Python 3.12 and Node.js 20 or newer. From the repository root in PowerShell, start the backend.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location backend
$env:AI_PROVIDER = "mock"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal from the repository root, start the frontend.

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [the local app](http://localhost:5173). The frontend defaults to [the local API](http://localhost:8000/docs). Keep the default hostnames for CORS or set the exact UI origin in `CORS_ORIGINS` and API origin in `VITE_API_URL`. Example environment files are provided. Installation needs the package registries or a prepared cache. The default workflow works offline afterward.

## Try the four-row demo

1. Choose **New data job** and download the sample or open [product_inventory_messy.csv](demo/product_inventory_messy.csv).
2. Upload the CSV, inspect the local suggestions and review excluded columns. Select **Upload & profile** to see examples before approval. Return to **Review mapping**.
3. Confirm the review checkbox and choose **Approve & clean**. Expect **4 exported rows, 1 accepted row, 3 quarantined rows and 5 rejected values**. Coverage is 80%. Mapped completeness is 69%. There are mixed units, an ambiguous dollar symbol and an unmarked price.
4. Compare previews and download cleaned CSV, validation JSON and quarantine CSV/JSON. Editing a mapping invalidates the current approval and result. Review and process again before downloading.

See the [demo guide](docs/demo-guide.md) for the exact results and a second exercise.

## Contract and data handling

- CSV supports UTF-8 (including BOM) and Windows-1252. The reader detects comma, semicolon, tab or pipe, checks widths, disambiguates headers and counts skipped empty records. Whitespace-only values are validated. Duplicate rows are reported and retained.
- Defaults are 10 MiB, 100,000 rows and 100 columns. Type hints use up to 256 nonblank values. Cleaning and validation check every mapped cell. Source previews show up to eight rows and 500 characters per value.
- Five targets remain available. Name is required. SKU retains leading zeros. Prices use Decimal. Stock is a nonnegative signed-64-bit-range integer. The sixth output column preserves currency evidence. There is no exchange-rate conversion. Review warnings before combining prices.
- Dates require a complete absolute calendar date and four-digit year. Ambiguous dates and single-separator three-digit amounts such as `1,234` are quarantined. Rejected targets are blank in the cleaned output. The raw values are in quarantine JSON. All CSV exports escape formula-like strings.
- **API 0.2.0 migration** requires literal `approved: true` on each submitted mapping. Omit unselected targets. Read price and stock previews as strings, accept the appended currency field and check currency warnings. See [request examples and migration details](docs/api-phase-a.md).
- The API uses separate process-local stores for ten uploads and ten processed results. Defaults expire after 30 minutes from creation, checked on store access. Oldest sessions may be evicted earlier. A restart clears sessions. Multipart temporary storage can use disk. Start over resets the UI and does not revoke copied URLs.

## Local and optional remote matching

Local suggestions use token and phrase matches, identifier rules, competing candidates and typo detection. Scores are ranking hints. Optional remote matching requires server configuration (`AI_PROVIDER=openai`, `AI_API_KEY`, optional `AI_BASE_URL`, `AI_MODEL`, and `AI_TIMEOUT_SECONDS` greater than 0 and at most 120). Keep secrets in the backend environment. The UI starts locally even with remote settings. A separate button can request sharing column names, inferred types and up to three pattern-masked examples per column. These examples may expose complete row contents. Use local matching for sensitive files. The optional evaluation CLI's real-provider mode is a separate explicit opt-in.

The adapter validates allowed targets, sources, operations, uniqueness and response structure. Invalid output gets at most one repair attempt. The user can continue manually. Provider text cannot supply executable transformations. See [security and limitations](docs/security.md).

## Workflow screenshots

| Workflow | Desktop | Mobile |
|---|---|---|
| Explainable mapping | [Alternatives](docs/images/mapping-1440.png) | [Review](docs/images/mapping-390.png) |
| Template reuse | [Schema drift](docs/images/templates-1440.png) | [Drift review](docs/images/templates-390.png) |
| Repair Studio | [Impact preview](docs/images/repair-desktop.png) | [Correction drafts](docs/images/repair-mobile.png) |

## Verification

The integration checkpoint has 213 distinct automated cases. Backend pytest covers 158 cases and PostgreSQL covers 30. The frontend unit command runs four draft tests. The Playwright suite runs 16 browser scenarios and five template logic tests. The evaluation datasets are separate.

Local synthetic measurements on 100,000 repeated inventory rows with 1% malformed stock took 868.4 ms to preview one correction and 787.2 ms to apply it. The benchmark process peaked at 175.4 MiB across all three sizes. See [method and limitations](docs/repair-studio.md#local-performance-and-limits). Held-out offline ranking matched 35 of 40 decisions with five abstentions on regional headers. These figures do not predict production performance.


Use the repository root with the backend Python environment active, no real keys and the frontend packages installed.

```powershell
$env:AI_PROVIDER = "mock"
$env:AI_API_KEY = ""
$env:PYTHONPATH = (Resolve-Path backend).Path
python -m pytest backend/tests -q
python backend/eval/run_eval.py
python backend/eval/run_eval.py --suite baseline
python backend/eval/run_eval.py --suite challenge
python backend/scripts/benchmark_workflow.py --repeats 3
1..3 | ForEach-Object { python backend/scripts/benchmark_pipeline.py }
Push-Location frontend
npm run test:unit
npx --no-install tsc -b --force
npm run build
$env:PW_CHANNEL = "msedge"
npm run test:e2e
Pop-Location
```

Playwright uses an installed Edge browser with the setting above. For the default browser, leave `PW_CHANNEL` unset and install Chromium once using `npx playwright install chromium`. The tests start dedicated local servers on ports 5178 and 8018, with mock matching and an empty API key. The active Python environment must provide uvicorn. A separate PostgreSQL job verifies migrations, integrity and restart persistence on an isolated service container. GitHub Actions also runs the backend suite and complete offline evaluation, TypeScript checks and production build, and Playwright with its lockfile-matched Chromium revision. Benchmark timings are informational.

The six baseline and three challenge fixtures are synthetic regression tests. The offline evaluation compares all 20 rows across six output fields, including currency, and checks status flags, warnings and quarantine reasons. Null decisions count as correct only where explicitly labeled. The evaluation uses simulated approval in memory, separate from the interactive API. These results cannot estimate real-world model accuracy.

- [Phase A benchmark medians and raw measurements](docs/benchmarks.md)
- [Offline evaluation evidence](docs/benchmarks/golden.json)
- [Architecture](docs/architecture.md) and [decisions](docs/decisions.md)
- [Development progress](DEVELOPMENT_PROGRESS.md) and [changelog](CHANGELOG.md)

## Current limits

The pipeline is bounded and in memory. CSV exports and reports are assembled before transmission. Templates live in the current browser profile. Repair history expires with the upload or processing root and allows 20 actions after initial processing. There is no persistent processing history, general-purpose record editor, custom schema editor, background processing, server-side identity or deployable multi-user security. A previous result URL remains accessible until expiry, eviction or restart. The local dashboard shows the current result only. No license has been selected.
