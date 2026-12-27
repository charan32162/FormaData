# FormaData · local architecture

Phase B1 depends on [Phase A](https://github.com/charan32162/FormaData/pull/2) at `e3112a5`. The application has two separate paths. Local processing requests use temporary sessions. An internal metadata service accepts an explicit trusted owner for database operations. There is no HTTP route to supply an owner, list users, persist a session or read another user's records.

```mermaid
flowchart LR
    UI[Local browser] --> HTTP[FastAPI routes]
    HTTP --> W[Workflow service]
    W --> T[Deterministic rules]
    W --> S[In-memory sessions]
    HTTP --> E[Export router]
    E --> S
    HTTP --> R[Readiness router]
    R --> D[Request-scoped session]
    D --> Q[Schema check]
    Q --> P[(PostgreSQL)]
    C[Trusted internal caller] --> M[Metadata service]
    M --> B[Repository inside transaction]
    B --> P
    A[Alembic CLI] --> P
```

| Module | Boundary |
|---|---|
| `app/main.py` and `app/api` | FastAPI setup, request handling, upload and provider adapters, export responses, readiness and safe HTTP errors |
| `app/schemas.py` and `app/config.py` | Pydantic wire contracts and validated environment settings |
| `app/services/workflow.py` | Explicit approval, source validation, deterministic processing, local result and reviewed plan snapshot |
| `app/services/metadata.py` | Trusted source registration and atomic recording of a completed run |
| `app/db/models.py` | Table definitions, relational guarantees and indexes |
| `app/db/repository.py` | SQL queries, owner-scoped lookup, insertion, update, deletion and schema checks |
| `app/db/session.py` | Lazy engine, pool, request-scoped session, transaction commit or rollback |
| `backend/migrations` | Explicit Alembic schema upgrades and a disposable test downgrade |

The readiness route is the only current database-backed HTTP operation. Missing configuration leaves PostgreSQL disabled. An unavailable configured database or a revision mismatch returns 503. Readiness checks version and table presence. Integration tests separately check columns, indexes, relationships and constraints. See [database design](database-design.md) and [decisions](decisions.md).

## Inventory workflow

The React client talks to a single local FastAPI process. All transformations are fixed Python operations. Approval is an explicit assertion from the local reviewer.

```mermaid
flowchart TD
  UI[React + TypeScript] -->|CSV, XLSX or JSON| U[FastAPI upload]
  U --> R[Format adapter in thread pool]
  R --> F[DataFrame of original strings]
  F --> P[Profile once]
  P --> S[(Upload session with frame and profile)]
  S --> M[Local token matcher]
  S -. explicit remote opt-in .-> A[Optional provider and one repair]
  A --> V[Validate recommendations]
  M --> V
  V --> H[Review mappings and exclusions]
  H -->|approved subset| D[Validate request and sources]
  S --> D
  D --> T[Deterministic cleaning and validation]
  T --> O[(Processed result session)]
  O --> E[CSV, XLSX, JSON and validation report]
  O --> Q[Quarantine CSV and JSON]
  O --> Z[Read-only evidence tools]
  Z --> J[Version-bound assistant panel]
  Q --> X[Draft overlays and preview]
  X -->|human confirmation| T
  E --> UI
  Q --> UI
```

## Intake and sessions

The handler reads up to the configured byte cap plus one after multipart processing. The framework may spool uploads to a temporary file. The synchronous reader and profiler run in the existing thread pool. No persistent worker is used.

One strict reader checks encoding, delimiter, record widths, row and column limits and builds columns of raw strings. Truly empty records are counted and skipped. Whitespace-only fields and quoted empty values remain eligible for validation. Duplicate headers receive suffixes. A type hint uses at most the first 256 nonblank values, with identifier headers treated as text. Missing counts and exact duplicate detection cover the entire frame.

A UUID identifies a frame and its profile in one locked store entry. Suggestions reuse it and processing reuses the bounded original preview. No secondary unbounded cache exists. Each type of session is capped at ten and the oldest is evicted on overflow. The default 30-minute lifetime starts separately for each upload and processed result. Expiry is checked on store access. Restart clears both stores.

## Decisions and execution

The mock provider matches tokens and phrases. Close competing sources remain unselected. A unique typo may be suggested for review. A configured remote adapter receives metadata only after an explicit request. Its output is constrained by target names, source existence, uniqueness, allowed operations and status checks. A repair cannot take a source from a valid independent mapping. Unresolved conflicts go to manual review.

The client requires a review checkbox and an approval action. Only selected mappings are submitted with literal true. Optional price currency metadata is approved within that mapping. The server validates uniqueness and membership and requires name. A request generation counter invalidates previous results, pending callbacks, errors and approval when mappings change, an upload starts or the workspace resets. Export and repair URLs depend on both the original upload and processing root remaining available.

### Mapping reuse and corrections

[Offline ranking](smart-mapping.md) returns up to three alternatives with heuristic evidence. [Browser-local templates](templates.md) store approved header selections and schema metadata, excluding samples and corrections. Applying one compares current headers, types and currency evidence. Missing or ambiguous sources need review. Applying a template clears the result and approval, including after a repair.

[Repair Studio](repair-studio.md) paginates the original quarantine. Drafts stay in the browser until preview. The server validates sparse source overlays using the approved mapping and the same transformation engine. The latest preview and explicit approval are required to publish a new version. A locked head check prevents duplicate or stale publication. Restore appends a version. Exports bind to a specific version and reconstruct corrected rows on demand. No repair history or template is written to the PostgreSQL foundation.

Cleaning reads each row with precomputed source positions and bounded caches for stock, price and date. Currency context participates in the price cache key. Python integers and Decimal values remain exact in object columns. The API and CSV format precise values as strings before pandas or browser numeric coercion. Date parsing uses explicit calendar components. No model code or expressions are evaluated.

## Accounting and outputs

`total_rows = processed_rows = exported_rows = accepted_rows + quarantined_rows`

Row numbers are one-based parsed record ordinals. A row can have several rejected cells and counts once as quarantined. The standardized output retains every parsed record. It contains the five target fields plus derived currency. Raw rejections are retained separately. Mapping coverage uses five possible targets. Completeness counts nonmissing mapped target cells. Currency warnings are separately visible and do not imply currency conversion.

Results use the same issue rows for both preview tabs. The first eight rows and up to 200 issues and rejected cells appear inline. The CSV writer formats rows directly into an in-memory buffer without copying the frame. Full reports are assembled in memory. See [API usage](api.md), [benchmark evidence](verification.md) and [security notes](security.md).
