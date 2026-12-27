# Troubleshooting

| Symptom | Check |
|---|---|
| Browser cannot reach the service | Start the API on loopback port 8000. Check /api/health. Use localhost:5173 for the UI or configure the exact CORS origin. Restart Vite after changing VITE_API_URL. |
| Workbook rejected | Export verified values into a macro-free XLSX. Remove formulas across all sheets. Check the header row and [limits](formats.md). |
| JSON rejected | Use a UTF-8 array with one flat object per row. Quote identifiers and preserve leading zeros as text. Avoid duplicate keys and nested fields. |
| A field is blank after reuse | Open the drift summary and compare alternatives. Ambiguity or incompatible samples can force a new selection. Reapprove after every edit. |
| Approval or preview disappeared | Edits invalidate prior decisions. Preview the current batch again. A conflict requires the latest version. Expired sessions require the original file. |
| Assistant shows fallback | Check the backend provider endpoint, credentials, model and timeout privately. Local analysis remains available. Never put keys in the browser. |
| Database readiness fails | Confirm the correct Compose project and password, then compare Alembic current and heads. Follow [migration instructions](migrations.md). Avoid resetting a volume to diagnose credentials. |
| Browser test cannot start | Activate the Python environment, free ports 8018 and 5178 and install the Playwright Chromium revision or set PW_CHANNEL to msedge on Windows. |
