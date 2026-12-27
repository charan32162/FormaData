# Architecture decisions

These are implementation decisions for the FormaData MVP. They favor an inspectable, low-dependency workflow over production infrastructure.

## ADR-001: AI is advisory and data transformation is deterministic

**Decision:** The mapping provider returns structured suggestions only. Pydantic and application checks validate target fields, source columns, confidence, mapping status, supported field-specific operations, and one-to-one uniqueness. One repair request is permitted after invalid output; unresolved mappings become `needs_review` while independent valid mappings are retained. Python applies approved mappings and cleaning rules; provider output is never executed.

**Rationale:** Users need to understand and approve what changes. Deterministic transformations are repeatable and testable, while provider recommendations can fail or be wrong.

**Trade-off:** A provider cannot express arbitrary transformations. New supported cleaning behavior must be implemented and tested in Python.

## ADR-002: Use masked samples as untrusted prompt data

**Decision:** The optional remote LLM provider receives column names, inferred types, and at most three short samples per column. Email, likely phone numbers, and some ID-like values are heuristically masked. The JSON is escaped and placed inside explicit untrusted-data delimiters with instructions not to treat it as directions. The application sends no file attachment. Even short samples can expose every cell of a small file. The user must opt in separately for each remote request.

**Rationale:** Small examples can disambiguate generic headers while limiting data exposure.

**Trade-off and residual risk:** Pattern-based masking can miss sensitive data or mask harmless values. Header names and remaining examples still leave the machine; prompt delimiters and instructions do not guarantee model isolation. This is not anonymization. Use mock mode for private data or do not enable a remote provider unless the data-sharing policy is acceptable.

## ADR-003: Keep sessions in bounded process memory

**Decision:** Do not add a database or raw-file storage in this MVP. The process holds at most 10 upload sessions and 10 processed results, checks a 30-minute TTL on access, and discards all state on restart.

**Rationale:** This keeps the core workflow demonstrable without introducing account, migration, retention, or cleanup requirements.

**Trade-off:** Sessions are lost on restart and do not work across multiple worker processes. This design is not a production deployment architecture.

## ADR-004: Bound and validate CSV ingestion before dataframe parsing

**Decision:** Accept only `.csv` filenames up to 255 printable characters, limit request reads to 10 MiB plus one byte for rejection, and cap files at 100,000 rows and 100 columns. Validate widths and quoting with one CSV reader before constructing the DataFrame. Count skipped empty records.

**Rationale:** Explicit limits make the in-memory MVP predictable and prevent malformed row shapes from being silently reinterpreted.

**Trade-off:** Valid files beyond those limits must be split or processed by a future streaming design.

## ADR-005: Preserve all rows and make invalidity explicit

**Decision:** Keep each parsed row in the cleaned output. Invalid target values become empty output fields and structured quarantine entries retain row number, source column, original raw value, target, stable reason code, explanation, processing stage, and severity. Separate CSV and JSON downloads expose the complete quarantine; the API preview is bounded. Validation issues are also reported. Each row is counted once as accepted or quarantined; quarantined values are counted individually.

**Rationale:** Rejecting or dropping questionable rows would hide data loss. A caller can use the report to inspect and correct issues.

**Trade-off:** Downstream consumers must use the quarantine/validation report or revalidate before relying on the cleaned output. The original source value is not placed back into the cleaned field. Row accounting is `total = processed = exported = accepted + quarantined`; multiple rejected values in one row do not increase the row quarantine count.

## ADR-006: Use a local mock provider by default

**Decision:** The default provider is deterministic and offline. An OpenAI-compatible provider is opt-in via environment configuration and a separate sharing action and sits behind the same adapter contract.

**Rationale:** Setup, tests, and golden evaluation work without credentials or network calls.

**Trade-off:** Mock suggestions are heuristic, not model predictions. The offline golden score measures the mock adapter against a small curated set only; it is not evidence of real-provider accuracy.

## ADR-008: Parse locale-aware numbers conservatively

**Decision:** Parse values with `Decimal`. If both `,` and `.` occur, the rightmost separator is the decimal marker and the other must form groups of exactly three digits. With a single separator, one or two trailing digits indicate a decimal; exactly three trailing digits are ambiguous and quarantined. Repeated separators and grouped spaces are accepted only when grouping is valid. Common currency symbols, signs, and accounting parentheses are supported.

**Rationale:** Guessing whether `1,234` means one thousand two hundred thirty-four or one point two three four can silently corrupt prices. Explicit rules make accepted conversions reproducible.

**Trade-off:** Some valid locale-specific values require user normalization before processing; ambiguous values remain available in quarantine rather than being guessed.

## ADR-009: Keep transformations closed and executable only in Python

**Decision:** Suggestions may use only the closed operation schema. Field-specific transformations currently allowed are `trim_whitespace` for name/SKU, `parse_numeric` for price/stock, and `parse_date` for date. Other operation literals are rejected for these targets. No generated code, `eval`, `exec`, or expressions are supported.

**Rationale:** A finite operation set is reviewable and covered by deterministic tests.

**Trade-off:** Extending the set requires an implementation, validation rules, and tests; provider text cannot introduce new behavior.

## ADR-010: Evaluate on real CSV fixtures, with provider modes separated

The six original files and three challenge files have manually authored expectations for all records. Evaluate five mapping decisions per file, six output cells per row and separate review, warning and rejection checks. A measured failure returns a nonzero status. Small synthetic samples demonstrate regression behavior only. Keep the optional real-provider run separate.

## ADR-007: Neutralize spreadsheet formula-like output

**Decision:** Prefix string values whose first non-whitespace/control character is `=`, `+`, `-`, or `@` with an apostrophe in CSV export.

**Rationale:** CSV data may be opened in spreadsheet software that interprets these cells as formulas.

**Trade-off:** A leading apostrophe changes how the displayed text appears in some tools. Verify exported data in the target spreadsheet software; this mitigation is not a guarantee across every consumer.

## ADR-011: Reject common ambiguous dates instead of inferring locale

**Decision:** Require complete absolute dates and a four-digit year. Quarantine ambiguous day and month choices even with timestamp suffixes. Retain the written calendar date.

**Rationale:** Silently applying month-first behavior can shift valid day-first dates to the wrong calendar day.

**Trade-off:** Users must review or normalize ambiguous dates before treating them as valid.

## ADR-012: Keep a downloadable sample and explicit demo results

**Decision:** Expose the checked-in supplier CSV as an input download in the upload workflow. It does not preload synthetic processed results or history. Label dashboard artwork as illustrative and keep live metrics empty until a real upload is processed.

**Rationale:** Reviewers can exercise the entire workflow offline without mistaking static artwork for a live result.

**Trade-off:** The sample is synthetic and covers only a small set of supplier-format edge cases.

## ADR-013 · Keep the price unit alongside its amount

Preserve the five mapping targets and derive currency from approved price evidence. A price can include a companion source with a separate currency marker. Conflicts are recoverable in quarantine. Preserve ambiguous markers, warn on mixed or incomplete evidence and perform no exchange-rate conversion. Use precise strings at the browser boundary and in CSV.

## ADR-014 · Review state belongs to the current mapping

Require an explicit true boolean on every applied mapping. Clear prior results and approval on edits. A generation counter ignores delayed responses without requiring a persistent backend. This protects the active view. Old result links still expire independently.

## ADR-015 · Keep the profile with the upload

Reuse one profile per upload until eviction. Limit type hints to 256 nonblank values while keeping validation exhaustive. This reduces repeated work but rare formats may be absent from the type hint.


## ADR-016 · Use synchronous SQLAlchemy 2 and Psycopg 3

Most Phase A handlers already run as synchronous FastAPI functions. A short synchronous transaction fits that execution model and the local concurrency target. Each operation receives a fresh session. The repository flushes changes to surface constraint failures, while the surrounding transaction commits once or rolls back on error. A bounded pool checks idle connections before checkout. Blocking work consumes worker capacity, so measure contention before considering an async driver.

## ADR-017 · Store metadata and explicit lineage in PostgreSQL

A foreign key from a run to a unique approval identifies its plan and exact source version. Composite owner keys prevent cross-owner approvals. UUIDs allow IDs to be allocated locally. Variable mapping choices fit a small bounded JSONB array. Queries depend on relational IDs and counts. CSV bytes, frames, samples and unbounded reports stay outside PostgreSQL. Later file storage will need its own access and deletion controls.

## ADR-018 · Keep persistence internal until identity exists

An upload ID proves no ownership. A default user or a browser-supplied owner ID could give unrelated clients access to the same data. B1 exposes only readiness, preserves temporary processing and exercises the repository through trusted callers. A completed result carries a snapshot of its approved request inside the service. The external response shape stays the same.

## ADR-019 · Use explicit migrations and disposable PostgreSQL tests

Alembic gives each schema change a reviewed upgrade path. Startup never silently creates or alters tables. Tests use PostgreSQL so JSONB, timestamp behavior, constraints and transaction rollback match the intended engine. The downgrade test runs only on a fresh generated database. The restart test uses a dedicated container so it cannot interrupt the development service when following the documented setup.

## Portfolio workflow decisions

- Normalize each input format into ordered strings. Parsing into a floating-point table can destroy identifiers and precision before validation. Output JSON uses strings and Excel uses explicit text cells.
- Inspect workbooks statelessly and re-upload on selection. This trades local I/O for fewer stored copies and an explicit worksheet boundary.
- Keep business calculations in Python. Optional assistant routing returns one category, so model text cannot directly supply a price, count or action.
- Revalidate every correction batch. This costs time on large inputs but includes linked currency checks and avoids a second incremental implementation.
- Keep approval and assistant history tied to the current version. The browser checks liveness when returning to the tab and every 30 seconds while visible. Network failures alone do not establish expiry.
- Keep UI preferences and mapping templates in browser storage. The PostgreSQL foundation remains separate until there is an authenticated ownership boundary.
