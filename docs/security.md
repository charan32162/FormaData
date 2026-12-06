# Security and privacy notes

This document describes implemented controls and known gaps for the FormaData MVP. It is not a penetration-test report or a production security certification.

## Implemented controls

- Uploads are read only up to the configured 10 MiB cap plus one byte, checked for a `.csv` extension, bounded to 100,000 rows and 100 columns, and limited to 255 printable filename characters. CSV record widths, quoting, encoding, and headers are checked before profiling.
- Uploaded filenames are sanitized and are not used to construct filesystem paths.
- CSV values are parsed as data; no shell, Python expression, or generated transformation code is executed.
- Mapping output is parsed through Pydantic models and checked against known targets/sources, unique assignments, and field-specific deterministic operations. Provider retries for repair are bounded to one.
- Provider prompts delimit metadata as untrusted input and heuristically mask email, phone-like, and some ID-like sample strings. Only column names, inferred types, and up to three short samples per column are sent to a configured remote provider—not the uploaded file or complete rows.
- API keys remain server-side and are not included in mapping responses or application log messages. Provider diagnostics log exception types, not raw request/response contents.
- Request validation errors return a stable generic 422 detail without echoing submitted data. Provider errors return actionable generic 502 responses.
- Exported strings beginning with spreadsheet formula markers after leading whitespace/control characters are prefixed to mitigate CSV formula injection. Both cleaned data and quarantine CSV pass through this safeguard.
- The API has configured CORS origins, and process-local state is bounded with TTL cleanup.

## Residual risks and deployment requirements

- Sample masking is pattern-based and is not anonymization. It can miss PII, and column names or unmasked examples still leave the machine when remote AI is enabled. Use mock mode for sensitive files unless provider processing is explicitly acceptable.
- The app has no authentication, authorization, tenant isolation, CSRF strategy, per-IP rate limiting, durable audit logging, or user-level deletion controls. Do not expose it directly to the public internet.
- The default API has no reverse-proxy body-size limit, request timeout policy, TLS termination, WAF, monitoring, or alerting. Configure body limits and timeouts at the proxy/server boundary as well as application limits.
- In-memory upload and result data are lost at restart, do not span multiple workers, and expire after 30 minutes. Do not use this as a durable record or multi-user service.
- Formula neutralization is consumer-dependent and can change how a leading apostrophe is displayed. Verify exports in the intended spreadsheet software.
- Dependency ranges are bounded in `backend/requirements.txt` and frontend lockfile; this work did not run a dedicated dependency vulnerability scanner.
- No production deployment, external penetration test, browser automation, or real-provider evaluation was performed.

## Safe operating configuration

- Keep `AI_PROVIDER=mock` for development and tests. Set provider keys only in the backend environment, never in the frontend or source control.
- Restrict `CORS_ORIGINS` to the exact frontend origin in deployed environments.
- Apply request-body and connection/read timeouts at the reverse proxy or hosting platform.
- Add authentication, user isolation, durable storage/retention, monitoring, backups, rate limiting, and incident response before handling customer data.
