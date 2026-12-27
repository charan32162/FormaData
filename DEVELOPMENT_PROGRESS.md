# Development progress

## Portfolio checklist

See the [final development log](docs/final-development-progress.md), [gallery](docs/gallery.md) and [current verification](docs/verification.md). Earlier milestones and counts below describe their original checkpoints.

## Integration checkpoint

The cumulative feature history is Phase A `e3112a5`, PostgreSQL B1 `d08ce41`, smart mapping `b39c8fc`, templates `fd4cf10` and Repair Studio `52e50e5`. Local verification passed 213 tests including two integration regressions for upload eviction and reapplying a template after correction. The Repair Studio diff contains 27 files, 12 modified and 15 new. The sections below record earlier milestones.

## Interactive Data Repair Studio · local verification

The template checkpoint `fd4cf10` follows smart mapping `b39c8fc`. The local repair branch adds paginated evidence, manual and suggested drafts, deterministic previews, approved versions, restore and audit exports. Repairs stay in the temporary session store. PostgreSQL persistence is unchanged.

[Design, API, screenshots, measurements and demo](docs/repair-studio.md). The reducer suite runs with `npm run test:unit` in the frontend CI job. Local offline evaluation matched all 45 golden mappings and 120 output cells. The held-out suite retained five regional terminology misses out of 40 decisions and zero incorrect automatic mappings.

## Phase B1 · local database foundation

Based on [Phase A PR #2](https://github.com/charan32162/FormaData/pull/2) at `e3112a51a841d06508415f92da32370b23748ece`. Phase A passed both CI runs and was marked ready for review without merging. The B1 branch descends directly from that commit.

- Built and checked revision `0001_b1` on PostgreSQL 16.15. Verified empty upgrade, repeated upgrade, disposable downgrade, re-upgrade, schema comparison, ownership, rollback, and durable metadata after a database container restart.
- Verified the Compose backend and database on loopback. During a database outage readiness returned 503, liveness and all four sample rows remained available, and readiness recovered after startup.
- Local results include 133 backend tests, 30 PostgreSQL integration tests, eight browser tests, TypeScript and production build passes. Nine mock fixtures matched all 45 mapping decisions and 120 output cells. A Starlette TestClient deprecation warning remains.
- Workflow syntax passed actionlint. The PostgreSQL CI job requires every collected test to pass. Independent review added concurrent version claims, timezone validation, schema drift and direct relational constraint checks. No authentication or automatic persistence of user workflows was added.

## Phase A · implementation and verification

- Started from clean main at 4bfa0f9 on feature/formadata-v2-phase-a. Audit baseline was 74 tests passing, a successful frontend build and six synthetic mock fixtures with first-row checks.
- Established an offline TestClient benchmark to time upload, suggestion, processing and download. Keep the original service-level benchmark alongside it.

- Pre-fix regression run against original application code: 25 failed and 12 passed. Captured three baseline runs at each size in docs/benchmarks. The original 74 tests passed in the audit.
- Implementing exact stock/price handling, explicit currency evidence, deterministic dates and reviewed mappings. No changes to deployment or persistence.

- After the core fixes, 111 tests passed. Switched the frontend to explicit review, revision checks and strings for exact values. The first production build succeeded. Added Playwright for repeatable browser checks.
- Extended all six baseline expectation files to cover both rows. Added three separate challenge fixtures with conflicts, large integers and malformed input.

- Added the optional explicit currency companion to price. Identical amounts with different currency evidence now have separate cache entries. Added regression cases for malformed time zones, unsupported currency evidence and values beyond the type sample.
- Local Edge browser checks passed for review, subsequent edits, delayed responses, mobile precision, all four downloads and ambiguous price selection. An initial test selector also matched the text “invalid date” when searching for “Valid”. It now requires the exact status label.

- Pre-review verification on Windows: 120 backend tests passed with one Starlette TestClient deprecation warning. A deliberate second-row label mismatch was caught. The nine-file mock evaluation matched 45 decisions and 120 transformed cells. The three review flags include one unmapped source decision. Ten cells were quarantined.
- Clean npm install, forced TypeScript checks, production build and seven browser tests passed. One earlier run timed out while creating an Edge page. The full unchanged suite passed on rerun in 25.5 seconds. All four downloads were read back. Playwright and Node type declarations are development-only dependencies.
- Three runs per size and path were measured before and after. At 100k rows the final TestClient median fell from 16.3274 s to 1.6960 s. Standalone CSV serialization fell from 0.6363 s to 0.5622 s. See [all timings and caveats](docs/benchmarks.md).
- Final review covered inconsistent delimiters, duplicate and competing headers, rate labels, price companion recovery, exact CSV quoting and missing golden predictions. Added tests for manual recovery, result expiration and cache overflow. The workflow now runs the backend suite, offline evaluation, TypeScript checks, production build and browser tests on pushes and pull requests.
- The final local suite includes 131 backend cases and eight browser cases. No external model requests, persistent storage, user accounts or hosted deployment. Phase B remains pending approval.

## Historical MVP snapshot

The remaining entries record the earlier MVP review. The Phase A log above and current API guide supersede old counts, privacy wording and project status.

- **Current phase:** Final engineering and deployment-readiness review; changes remain local and uncommitted.
- **Status:** The complete backend suite passes (74 tests) and the frontend TypeScript/Vite production build passes; the offline mock evaluation reports 30/30 mapping fields, 6/6 exact dataset mappings, and 30/30 representative transformed fields. A live local HTTP workflow completed through exports. Real-provider evaluation, deployment, and browser-driven E2E have not been performed.
- **Repository starting state:** Greenfield aside from the initial README and Python-oriented `.gitignore`.
- **Persistence:** Deferred. Uploads and processed results are held in bounded, short-lived process memory; no raw dataset is written to disk.

## Phase status

| Phase | Status | Notes |
|---|---|---|
| 0 — Repository/architecture | Complete | Audited the greenfield repository; documented architecture, limits, risks, and acceptance boundaries here and in the README. |
| 1 — Repository foundation | Complete | React/Vite/TypeScript/Tailwind and modular FastAPI/Pydantic/pandas foundations, environment templates, ignore rules, and Windows run instructions. |
| 2 — Frontend foundation | Complete | Responsive dashboard, accessible navigation, reusable table/metric components, and empty/loading/error states. |
| 3 — CSV upload/profile | Complete | 10 MiB/100,000-row/100-column bounds, filename handling, encoding/delimiter handling, duplicate headers, strict record widths, profile, and preview. |
| 4 — Target schema | Complete | Predefined Product Inventory schema returned by API and shown in mapping review. |
| 5 — AI mapping | Complete | Mock provider works by default; optional OpenAI-compatible adapter receives escaped metadata and masked samples; output shape, confidence, source columns, status, and uniqueness are validated; failures allow manual mapping and retry. |
| 6 — Human mapping review | Complete | Review/edit/unmap per field; unique source selection; product name mapping required before approval. |
| 7 — Deterministic cleaning | Complete | Decimal-based US/EU numeric parsing, explicit ambiguity rejection, currency signs/grouping, and ISO date normalization. |
| 8 — Validation | Complete | Structured quarantine preserves original row, source column, value, target, reason, explanation, stage, and severity. |
| 9 — Preview/report | Complete | Original/cleaned preview, quality/mapping coverage, accepted/quarantined counts, issues, and reviewable quarantine values. |
| 10 — Export | Complete | All-row cleaned CSV, validation JSON, and full quarantine CSV/JSON; spreadsheet formula markers are escaped. |
| 11 — Persistence | Deferred | Intentionally skipped until core workflow stability and storage requirements are established. |
| 12 — Quality/hardening | Complete for current scope | Final backend suite passes, including 100,000-row transformation, locale parsing, provider repair/fallback, typo-candidate review, quarantine recovery, row accounting, and safe quarantine CSV. TypeScript check and Vite production build succeed. Security limitations remain documented. |
| 13 — Deployment | Deferred | No cloud account, credentials, or target environment were provided; README documents a reasonable hosting shape and local setup. |
| 14 — Portfolio preparation | Complete for requested scope | README, architecture, demo, security, and decision documents include a demo workflow, Mermaid diagrams, deployment gaps, and concise interview notes. Screenshots and hosted demo remain out of scope. |

## Acceptance criteria

- [x] Frontend and backend have documented local startup commands.
- [x] CSV upload and Python profiling use conservative bounds.
- [x] Suggestions are reviewed by a person before deterministic transformations run.
- [x] AI receives column names/types and a small set of masked samples; no complete rows or uploaded files are sent.
- [x] Invalid values are preserved in structured quarantine CSV/JSON and separate from cleaned target values.
- [x] Cleaning, validation, preview, quality metrics, and all-row exports are connected end to end.
- [x] Six CSV fixtures independently specify expected mappings and representative transformed rows; offline evaluation calculates actual metrics and flags a typo candidate for human review.
- [x] Export behavior clearly includes invalid rows and protects formula-like text.
- [x] Environment templates, tests, demo CSV, README, changelog, and CI are included.
- [x] Record baseline and per-task backend test counts; frontend production build passes at baseline and after each task.
- [ ] Production deployment, screenshots, and durable processing history.

## Risks and known limitations

- In-memory sessions are local-process state and do not work across multiple workers or survive a restart.
- The optional provider is OpenAI chat-completions compatible; no provider credentials are included or required for mock mode.
- Numeric separators with a single three-digit fractional/group segment are deliberately treated as ambiguous; review and normalize these values in quarantine.
- Common ambiguous slash/dot/hyphen dates are rejected and quarantined; other date strings should still be validated before operational use.
- The quality score is a simple completeness indicator, not an assurance of semantic correctness.
- Current issue previews cap the inline list; the JSON report includes the full validation issue list.
- This MVP is unauthenticated and is not represented as production- or enterprise-secure.
- Sample masking is heuristic and does not guarantee anonymization.

## Hardening verification history

| Checkpoint | Backend tests | Frontend production build |
|---|---:|---|
| Baseline before hardening | 14 passed | Passed |
| Task 1 — security audit/fixes | 16 passed | Passed |
| Task 2 — ingestion/cleaning edge cases | 35 passed | Passed |
| Task 3 — provider failures/mock coverage | 42 passed | Passed |
| Task 4 — offline golden evaluation | 42 passed | Passed |
| Task 5 — documentation/decisions | 42 passed | Passed |
| Final polish baseline | 65 passed | Passed |
| Final polish verification | 71 passed | Passed |
| Final evaluation regression verification | 74 passed | Passed |

The earlier task 4 evaluation was metadata-only. The current runner uses six distinct synthetic supplier CSV fixtures, compares 30 mapping fields and six representative cleaned rows, and calculates metrics from actual predictions. The current mock run reports 30/30 field mappings, 6/6 exact mappings, and 30/30 representative transformed fields. The misspelled `Stok Count` header now yields a low-confidence `needs_review` candidate; no automatic validation was relaxed. The separate ambiguous price value remains quarantined, with one human-review flag, one quarantined value, and zero evaluation failures. This synthetic mock result is not a claim about a real model. Real-provider evaluation was not performed in this pass.

The reproducible single-run benchmark reported:

| Rows | Profile | Clean + validate | CSV export |
|---:|---:|---:|---:|
| 1,000 | 0.109 s | 0.016 s | 0.020 s |
| 10,000 | 0.859 s | 0.112 s | 0.075 s |
| 100,000 | 8.203 s | 0.823 s | 0.628 s |

These are machine-specific observations, not CI thresholds. Peak process memory was not measured.

## Next steps

1. Review the local changes and run the Windows commands in `README.md`.
2. Try the mapping and quarantine workflow in the browser with a non-sensitive supplier file.
3. If persistence is needed, add a database-backed metadata/session design without retaining raw files indefinitely.
4. Choose a deployment target before introducing deployment configuration.

Architecture trade-offs and operating boundaries are recorded in [docs/decisions.md](docs/decisions.md). Additional guides: [architecture](docs/architecture.md), [demo](docs/demo-guide.md), and [security](docs/security.md).
