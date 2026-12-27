# Security and privacy · local Phase B1

Use only on a trusted machine with a single local user. Bind the API and frontend to loopback. The service has no authentication, authorization or tenant isolation. A session ID is sufficient to retrieve corresponding results. CORS limits browser origins and provides no owner checks. Public deployment is outside Phase B1.

## PostgreSQL boundary

The only database-backed HTTP route is the readiness check. Metadata writes require a trusted internal caller. Do not accept an owner ID from an unauthenticated request. The database enforces the owner relationship on versions, approvals and events. These constraints do not establish a caller's identity.

The development database runs on loopback with a named volume. Protect its password and contents. Subject IDs, column names, labels, file fingerprints and object keys can be sensitive. Deleting a dataset cascades through its metadata, including audit events. It does not delete files outside PostgreSQL. Configure least-privilege roles and external artifact deletion before considering shared use. See [environment configuration](environment.md).

## Controls and residual risks

- CSV, XLSX and flat JSON intake sanitizes filenames, checks content and record structure, and defaults to 10 MiB, 100,000 rows and 100 columns. The original filename never determines a storage path. Multipart handling precedes the application cap and can spool to temporary disk. Current limits do not guarantee a maximum process working set.
- Parsed frames, profiles and results are process-local. Ten uploads and ten results can be retained. Expiration defaults to 30 minutes per entry and cleanup occurs on later store operations. A processed frame can remain allocated after upload eviction, but all downloads and assistant queries require the live upload. Start over clears the current UI. It does not revoke copied download links or guarantee erasure at a deadline. Keep exported files private.
- Matching starts locally. A configured remote adapter requires a separate per-request affirmative choice. Remote prompts include unmasked column names, inferred types and up to three nonblank sample strings per column truncated to 120 characters and heuristically masked. Samples can disclose entire row contents, especially for small files. Masking may miss sensitive text. Avoid remote matching for sensitive inputs.
- Provider metadata is delimited and escaped as untrusted data. Prompt instructions alone cannot prevent misleading suggestions. Application checks restrict target fields, source membership, operations and duplicate assignments. Invalid replies get at most one repair. Manual choice remains possible. No provider-generated code runs. A local API caller can assert approval directly, so this is not an authenticated audit trail.
- Keep keys only in backend environment configuration. Request-model validation returns a generic 422. Provider errors log exception class rather than prompt or upstream body. Treat URLs, raw rejected cells, previews and report files as sensitive. The local evaluation is mock by default. Do not use real-provider mode unless intentionally sharing the fixture samples.
- Cleaned and quarantine CSV strings starting with formula markers after whitespace or control characters receive an apostrophe. This can change their display and is consumer-dependent. Download quarantine JSON for exact rejected originals. Numeric CSV columns require text import in spreadsheet tools that coerce large values.
- Before shared use, add user isolation, deletion controls, request and rate limits, operational monitoring, encrypted storage and appropriate recovery procedures. No public-service security verification, penetration testing or external provider evaluation is claimed.

## Workbooks and questions

A workbook preview resends the selected file to the local API. Sheet names can appear in URL logs. Workbook cell formulas are rejected. XLSX output uses literal text cells. JSON uses strings to avoid coercion. Inspect the [resource limits](formats.md) before using large inputs. Uploaded workbooks and local browser storage should be treated as sensitive.

The assistant sends no dataset to its optional classifier. With consent it sends the current question. A user could type sensitive values into that question. Use the offline default for private work. The server validates the routing category and computes all evidence locally. See [assistant controls](ai-assistant.md).
