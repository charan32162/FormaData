# Changelog

Notable project changes are recorded here.

## 0.3.0 · Portfolio checkpoint

- Add explicit Excel worksheet selection, flat JSON, safe text exports and shared profiling.
- Add ranked mapping alternatives, template drift review, reversible repair versions and correction reports.
- Add version-bound question answering with offline rules and optional consented intent classification.
- Add responsive themes, keyboard controls and current-session charts.
- Existing CSV requests remain supported. Intake now caps data at 600,000 cells and cell length at 32,767. Original and corrected downloads require both sessions. See [limits](docs/formats.md).

## Historical · Phase B1 · PostgreSQL foundation

- Add nine metadata tables, a reversible Alembic migration, SQLAlchemy 2 sessions, Psycopg 3 and a trusted internal recording service.
- Add optional database readiness and a loopback Docker Compose environment. Preserve the Phase A API and temporary CSV workflow.
- Add PostgreSQL service-container CI and isolated migration, ownership, rollback and restart tests. See [database design](docs/database-design.md).

## Historical · Phase A · API 0.2.0

- Run the complete offline evaluation and Chromium browser checks in CI alongside backend tests and the frontend build.
- Reject inconsistent row widths across supported delimiters, retain rejected price companions and quote embedded line breaks consistently in CSV exports.

- Require explicit approval for selected mappings. Reject null, duplicate, invalid or unapproved selections. See [API migration](docs/api-phase-a.md).
- Prevent identifier/name collisions, abstain on competing headers, preserve typo review and reserve valid assignments during provider repair.
- Require explicit remote sharing, retain manual review and drop remote font loading.
- Validate complete dates, preserve nullable large stock integers and Decimal previews, and append currency evidence to the cleaned export. Currency warnings and conflicting units are reported without conversion.
- Reuse a session profile, bound type inference and reconcile blank records. Keep all-row exports and formula protection.
- Invalidate stale requests and results, align preview validation labels, show current-run dashboard values, and make the four-row sample available on mobile.
- Expand the golden evaluator to all transformed rows and add backend regressions and local Edge/Chromium workflow tests. See [measurements](docs/benchmarks.md).

## [0.1.0] - 2026-11-29

### Added
- Responsive dashboard and guided CSV upload, mapping review, preview, report, and export workflow.
- FastAPI backend for bounded CSV profiling, validated mapping suggestions, deterministic cleaning, validation, and safe downloads.
- Default mock mapping adapter and optional OpenAI-compatible provider that receives column metadata and limited masked samples.
- Backend workflow tests, demo inventory data, environment templates, CI, Windows setup instructions, and project progress notes.
- Locale-aware Decimal parsing, structured recoverable quarantine, and a downloadable quarantine report.
- One bounded provider-repair attempt with partial-mapping preservation and human-review fallback.
- Six independent synthetic supplier CSV fixtures with a calculated offline mapping/transformation evaluation.
- Explicit remote-AI data-sharing disclosure and a frontend quarantine review/download experience.
- Quarantine CSV export with spreadsheet-formula neutralization, explicit row-accounting checks, and stable generic API validation errors.
- Downloadable sample supplier CSV, architecture/demo/security guides, and a reproducible 1k/10k/100k pipeline benchmark script.
- Results show missing mapped values; the mock flags a unique misspelled header for human review rather than silently accepting it, and ambiguous candidates remain unmapped.

### Security and data handling
- Uploaded files are restricted by file size, row count, column count, and extension, kept in memory, and expire after 30 minutes.
- Formula-like CSV export values are neutralized; invalid rows remain in the all-row export.
- Remote AI requests never include the complete file or full rows; limited masked samples may be included, and masking is explicitly documented as heuristic.
