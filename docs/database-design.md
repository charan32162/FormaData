# Phase B1 database design

The database answers four questions about a recorded run. Who owned the input? Which version was reviewed? Which rules produced the result? Where is the export reference? The public CSV workflow still uses temporary sessions. Only internal code with a supplied identity can record metadata. This foundation does not enable shared access.

## Entity relationships

```mermaid
erDiagram
    USERS ||--o{ DATASETS : owns
    DATASETS ||--o{ DATASET_VERSIONS : contains
    DATASET_VERSIONS ||--o{ MAPPING_VERSIONS : supports
    MAPPING_VERSIONS ||--o| MAPPING_APPROVALS : receives
    MAPPING_APPROVALS ||--o{ PROCESSING_RUNS : authorizes
    PROCESSING_RUNS ||--o| VALIDATION_SUMMARIES : summarizes
    PROCESSING_RUNS ||--o{ EXPORT_ARTIFACTS : produces
    DATASETS ||--o{ AUDIT_EVENTS : records
    USERS {
        uuid id PK
        string subject UK
    }
    DATASETS {
        uuid id PK
        uuid owner_id FK
        string label
        timestamptz expires_at
    }
    DATASET_VERSIONS {
        uuid id PK
        uuid dataset_id FK
        uuid owner_id FK
        int version
        string source_sha256
        bigint byte_count
        int row_count
        int column_count
    }
    MAPPING_VERSIONS {
        uuid id PK
        uuid dataset_version_id FK
        uuid owner_id FK
        int version
        string schema_version
        jsonb selections
    }
    MAPPING_APPROVALS {
        uuid id PK
        uuid mapping_version_id FK, UK
        uuid approved_by FK
    }
    PROCESSING_RUNS {
        uuid id PK
        uuid approval_id FK
        string rules_version
        string status
        timestamptz finished_at
    }
    VALIDATION_SUMMARIES {
        uuid id PK
        uuid run_id FK, UK
        int total_rows
        int accepted_rows
        int quarantined_rows
        int quarantine_count
        int quality_score
    }
    EXPORT_ARTIFACTS {
        uuid id PK
        uuid run_id FK
        uuid storage_key UK
        string kind
        bigint byte_count
        timestamptz expires_at
    }
    AUDIT_EVENTS {
        uuid id PK
        uuid dataset_id FK
        uuid actor_id FK
        string action
    }
```

Every table also has a server-generated `created_at` with time zone. The diagram shows logical relationships. Several foreign keys use two columns to enforce ownership.

## Why the nine tables exist

| Table | Responsibility and guarantees |
|---|---|
| users | A unique, nonblank identity subject. A future trusted identity system must establish this subject. No login, password or pre-created account is included. |
| datasets | A stable label and retention deadline for a user's collection of uploads. A rename leaves the versions intact. |
| dataset_versions | One snapshot per positive version number within a dataset. Its UUID comes from the upload. The SHA-256 digest, size and dimensions identify the input without copying CSV cells. |
| mapping_versions | One selection set per positive mapping number within a source version. A schema version explains the target vocabulary. JSONB holds one to five selections with a 32 KiB serialized limit. |
| mapping_approvals | A row means the owner approved that particular selection set. A unique mapping reference prevents duplicate approvals. A changed plan receives its own version and approval. |
| processing_runs | An execution points to one approval. Multiple attempts may use that approval. The local process UUID prevents duplicate recording. A running attempt has no finish time. Completed and failed attempts require one. |
| validation_summaries | At most one compact set of counts per run. Accepted plus quarantined rows must equal the total. Rejected cells can outnumber rejected rows. The quality score stays between 0 and 100. |
| export_artifacts | A unique opaque object key, kind, size and expiry. Each of the four supported output kinds can occur once per run. No paths, public URLs or file contents are stored. |
| audit_events | A dataset-scoped timeline of bounded action codes such as `mapping.approved`. It contains no row samples or error dumps. It shares the dataset's deletion policy. |

## Ownership, retention and queries

The dataset points to a user. Each input and mapping version carries its parent's owner in a composite foreign key. The approval pair `(mapping_version_id, approved_by)` must match `(id, owner_id)` on the mapping. An approval for someone else's mapping fails in PostgreSQL even if both users exist. Audit events use the same pattern. Runs and outputs inherit ownership through the approval chain.

A user's deletion is restricted while they own datasets. Dataset deletion cascades to versions, approvals, runs, summaries, artifact references and audit events. An external object would need independent removal. Only metadata exists in this phase. The repository requires timezone-aware expiry timestamps at creation and uses the current statement time to exclude expired datasets from normal lookup, while allowing owner-scoped deletion. Export deadlines inherit the dataset deadline in the recording service. B1 provides neither automatic cleanup nor an immutable compliance log.

Indexes cover owner and creation time, dataset event time, runs per approval, and dataset and artifact expiry. Composite unique keys cover per-parent version searches and per-run export kinds. PostgreSQL also indexes primary and unique keys. There is no index on the mapping JSON because B1 retrieves a plan by version.

## Recording a run

1. A trusted local caller opens `transaction(engine)` and passes its session to `MetadataRepository`. The caller supplies the known owner, dataset and original bytes corresponding to the parsed profile.
2. `register_version` records a fingerprint and dimensions. The caller chooses a positive version number. Concurrent claims to the same number are rejected by the unique constraint.
3. `workflow.process_dataset` validates the upload ID, selections, sources and required name. It returns the completed response together with a snapshot of the reviewed plan. Only the response crosses the HTTP boundary.
4. `record_approved_run` checks the owner, source UUID and row count. It writes the selections, approval, run, summary, supplied artifact references and two events in one transaction. An exception rolls back the metadata unit. The local in-memory workflow and any external files are outside this transaction.

Version creation is append-only by convention in these operations. A privileged SQL caller can change records. The metadata service trusts its internal caller to provide matching bytes, real artifact keys and authenticated ownership in future integrations. A digest alone cannot reconstruct input files. No user-facing persistence endpoints are enabled.
