# Local API 0.3.0

FastAPI exposes interactive contracts at [local docs](http://127.0.0.1:8000/docs). Keep upload and process IDs private. Use a single loopback worker.

1. POST multipart `file` to `/api/uploads` for CSV or JSON. For XLSX, preview with `POST /api/workbooks` and submit `/api/uploads?sheet=Inventory&header=1` with the file. See [format rules](formats.md).
2. `HEAD /api/uploads/{upload_id}` checks availability. `GET /api/schema` lists targets. POST `{"upload_id":"<id>","allow_remote":false}` to `/api/mappings/suggest`. Review candidates and explicitly select each desired source.
3. POST to `/api/process` only after review. Each selected source must exist and be unique. Name is required. Example payload for the demo
```json
{"upload_id":"<id>","mappings":[{"target_field":"name","source_column":"Product Name","approved":true},{"target_field":"price","source_column":"Price USD","approved":true}]}
```
4. Use the resulting `process_id` as the version. [Repair endpoints](repair-studio.md#http-contracts) cover pages, previews, explicit publication, immutable history and audit downloads. [Assistant endpoint](ai-assistant.md) accepts the upload/version pair. After publication, use the new version for questions.
5. GET `/api/exports/{process_id}/` followed by `cleaned.csv`, `cleaned.json`, `cleaned.xlsx`, `quarantine.csv`, `quarantine.json` or `validation.json`. These exports include only approved target fields and derived currency in the standardized schema. Unselected target slots stay blank.

For service checks use `GET /api/health` and `GET /api/ready`. Invalid files normally return 400 or 415, oversize requests 413, invalid request fields 422, absent sessions 404 and stale updates 409. See [CSV migration history](api-phase-a.md).
