# Architecture decisions

These are implementation decisions for the FormaData MVP. They favor an inspectable, low-dependency workflow over production infrastructure.

## ADR-001: AI is advisory and data transformation is deterministic

**Decision:** The mapping provider returns structured suggestions only. Pydantic and application checks validate target fields, source columns, confidence, mapping status, and one-to-one uniqueness. Python applies the approved mappings and cleaning rules; provider output is never executed.

**Rationale:** Users need to understand and approve what changes. Deterministic transformations are repeatable and testable, while provider recommendations can fail or be wrong.

**Trade-off:** A provider cannot express arbitrary transformations. New supported cleaning behavior must be implemented and tested in Python.

## ADR-002: Use masked samples as untrusted prompt data

**Decision:** The optional LLM provider receives column names, inferred types, and at most three short samples per column. Email, likely phone numbers, and some ID-like values are masked. The JSON is escaped and placed inside explicit untrusted-data delimiters with instructions not to treat it as directions. Full rows and uploaded files are never sent.

**Rationale:** Small examples can disambiguate generic headers while limiting data exposure.

**Trade-off and residual risk:** Pattern-based masking can miss sensitive data or mask harmless values. Header names and remaining examples still leave the machine; prompt delimiters and instructions do not guarantee model isolation. Use mock mode for private data or do not enable a remote provider unless the data-sharing policy is acceptable.

## ADR-003: Keep sessions in bounded process memory

**Decision:** Do not add a database or raw-file storage in this MVP. The process holds at most 10 upload sessions and 10 processed results, applies a 30-minute TTL, and discards all state on restart.

**Rationale:** This keeps the core workflow demonstrable without introducing account, migration, retention, or cleanup requirements.

**Trade-off:** Sessions are lost on restart and do not work across multiple worker processes. This design is not a production deployment architecture.

## ADR-004: Bound and validate CSV ingestion before dataframe parsing

**Decision:** Accept only `.csv` filenames up to 255 printable characters, limit request reads to 10 MiB plus one byte for rejection, and cap files at 100,000 rows and 100 columns. Validate record width and CSV quoting before pandas parsing.

**Rationale:** Explicit limits make the in-memory MVP predictable and prevent malformed row shapes from being silently reinterpreted.

**Trade-off:** Valid files beyond those limits must be split or processed by a future streaming design.

## ADR-005: Preserve all rows and make invalidity explicit

**Decision:** Keep each parsed row in the cleaned output. Invalid target values become empty output fields with row-level validation issues; exports always include all rows and state this behavior.

**Rationale:** Rejecting or dropping questionable rows would hide data loss. A caller can use the report to inspect and correct issues.

**Trade-off:** Downstream consumers must use the report or revalidate before relying on the output.

## ADR-006: Use a local mock provider by default

**Decision:** The default provider is deterministic and offline. An OpenAI-compatible provider is opt-in via environment configuration and sits behind the same adapter contract.

**Rationale:** Setup, tests, and golden evaluation work without credentials or network calls.

**Trade-off:** Mock suggestions are heuristic, not model predictions. The offline golden score measures the mock adapter against a small curated set only; it is not evidence of real-provider accuracy.

## ADR-007: Neutralize spreadsheet formula-like output

**Decision:** Prefix string values whose first non-whitespace/control character is `=`, `+`, `-`, or `@` with an apostrophe in CSV export.

**Rationale:** CSV data may be opened in spreadsheet software that interprets these cells as formulas.

**Trade-off:** A leading apostrophe changes how the displayed text appears in some tools. Verify exported data in the target spreadsheet software; this mitigation is not a guarantee across every consumer.
