# Development progress

## Current snapshot

- **Current phase:** MVP core workflow and hardening.
- **Status:** Implemented and locally verified: 14 backend tests pass and the frontend production build succeeds.
- **Repository starting state:** Greenfield aside from the initial README and Python-oriented `.gitignore`.
- **Persistence:** Deferred. Uploads and processed results are held in bounded, short-lived process memory; no raw dataset is written to disk.

## Phase status

| Phase | Status | Notes |
|---|---|---|
| 0 — Repository/architecture | Complete | Audited the greenfield repository; documented architecture, limits, risks, and acceptance boundaries here and in the README. |
| 1 — Repository foundation | Complete | React/Vite/TypeScript/Tailwind and modular FastAPI/Pydantic/pandas foundations, environment templates, ignore rules, and Windows run instructions. |
| 2 — Frontend foundation | Complete | Responsive dashboard, accessible navigation, reusable table/metric components, and empty/loading/error states. |
| 3 — CSV upload/profile | Complete | Bounded upload, encoding/delimiter handling, duplicate headers, profile, inferred types, missing values, duplicate-row count, and preview. |
| 4 — Target schema | Complete | Predefined Product Inventory schema returned by API and shown in mapping review. |
| 5 — AI mapping | Complete | Mock provider works by default; optional OpenAI-compatible adapter; output shape, confidence, source columns, mapping status, and uniqueness are validated; provider failures allow manual mapping and retry. |
| 6 — Human mapping review | Complete | Review/edit/unmap per field; unique source selection; product name mapping required before approval. |
| 7 — Deterministic cleaning | Complete | Text trimming, missing normalization, currency/number parsing, integer stock parsing, and ISO date normalization. |
| 8 — Validation | Complete | Deterministic row issues for required product name, price, stock, and mapped date; invalid rows remain visible. |
| 9 — Preview/report | Complete | Original/cleaned preview, total/valid/invalid/missing counts, quality score, and row-level report. |
| 10 — Export | Complete | All-row cleaned CSV and validation JSON; spreadsheet formula markers are escaped. |
| 11 — Persistence | Deferred | Intentionally skipped until core workflow stability and storage requirements are established. |
| 12 — Quality/hardening | Complete for MVP | 10 backend workflow tests pass; TypeScript check and Vite production build succeed. Security limitations remain documented. |
| 13 — Deployment | Deferred | No cloud account, credentials, or target environment were provided; README documents a reasonable hosting shape and local setup. |
| 14 — Portfolio preparation | Partial | README and architecture are in place. Screenshots, hosted demo, interview packet, and 25 interview Q&As remain future work. |

## Acceptance criteria

- [x] Frontend and backend have documented local startup commands.
- [x] CSV upload and Python profiling use conservative bounds.
- [x] Suggestions are reviewed by a person before deterministic transformations run.
- [x] AI receives column metadata only; no row values are sent to the provider.
- [x] Cleaning, validation, preview, quality metrics, and all-row exports are connected end to end.
- [x] Export behavior clearly includes invalid rows and protects formula-like text.
- [x] Environment templates, tests, demo CSV, README, changelog, and CI are included.
- [x] Run backend tests and frontend production build.
- [ ] Production deployment, screenshots, processing history, and interview-preparation materials.

## Risks and known limitations

- In-memory sessions are local-process state and do not work across multiple workers or survive a restart.
- The optional provider is OpenAI chat-completions compatible; no provider credentials are included or required for mock mode.
- Date parsing can be ambiguous across regional formats; validate dates before using them operationally.
- The quality score is a simple completeness indicator, not an assurance of semantic correctness.
- Current issue previews cap the inline list; the JSON report includes the full validation issue list.
- This MVP is unauthenticated and is not represented as production- or enterprise-secure.

## Next steps

1. Run the exact backend tests and frontend production build in `README.md`; fix any failures.
2. Try the included messy inventory sample in the browser and verify both download outputs.
3. If persistence is needed, add a database-backed metadata/session design without retaining raw files indefinitely.
4. Choose a deployment target before introducing deployment configuration.
