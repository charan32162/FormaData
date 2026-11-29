# Development progress

## Current snapshot

- **Current phase:** MVP hardening complete.
- **Status:** Verified after all five hardening tasks: 42 backend tests pass, frontend TypeScript/Vite production build succeeds, and the offline mock evaluation scores 24/24 field matches.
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
| 7 — Deterministic cleaning | Complete | Text trimming, missing normalization, currency/number parsing, integer stock parsing, and ISO date normalization. |
| 8 — Validation | Complete | Deterministic row issues for required product name, price, stock, and mapped date; invalid rows remain visible. |
| 9 — Preview/report | Complete | Original/cleaned preview, total/valid/invalid/missing counts, quality score, and row-level report. |
| 10 — Export | Complete | All-row cleaned CSV and validation JSON; spreadsheet formula markers are escaped. |
| 11 — Persistence | Deferred | Intentionally skipped until core workflow stability and storage requirements are established. |
| 12 — Quality/hardening | Complete for MVP | 42 backend tests pass; TypeScript check and Vite production build succeed. Security limitations remain documented. |
| 13 — Deployment | Deferred | No cloud account, credentials, or target environment were provided; README documents a reasonable hosting shape and local setup. |
| 14 — Portfolio preparation | Partial | README and architecture are in place. Screenshots, hosted demo, interview packet, and 25 interview Q&As remain future work. |

## Acceptance criteria

- [x] Frontend and backend have documented local startup commands.
- [x] CSV upload and Python profiling use conservative bounds.
- [x] Suggestions are reviewed by a person before deterministic transformations run.
- [x] AI receives column names/types and a small set of masked samples; no complete rows or uploaded files are sent.
- [x] Cleaning, validation, preview, quality metrics, and all-row exports are connected end to end.
- [x] Export behavior clearly includes invalid rows and protects formula-like text.
- [x] Environment templates, tests, demo CSV, README, changelog, and CI are included.
- [x] Record baseline and per-task backend test counts; frontend production build passes at baseline and after each task.
- [ ] Production deployment, screenshots, processing history, and interview-preparation materials.

## Risks and known limitations

- In-memory sessions are local-process state and do not work across multiple workers or survive a restart.
- The optional provider is OpenAI chat-completions compatible; no provider credentials are included or required for mock mode.
- Date parsing can be ambiguous across regional formats; validate dates before using them operationally.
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

The task 4 mock evaluation covers 6 synthetic golden cases: 24/24 field mappings and 6/6 exact cases; precision and recall are both 100% on this small fixture. No real LLM evaluation was run.

## Next steps

1. Run the exact backend tests and frontend production build in `README.md`; fix any failures.
2. Try the included messy inventory sample in the browser and verify both download outputs.
3. If persistence is needed, add a database-backed metadata/session design without retaining raw files indefinitely.
4. Choose a deployment target before introducing deployment configuration.

Architecture trade-offs and operating boundaries are recorded in [docs/DECISIONS.md](docs/DECISIONS.md).
