# Changelog

Notable project changes are recorded here.

## [0.1.0] - 2026-11-29

### Added
- Responsive dashboard and guided CSV upload, mapping review, preview, report, and export workflow.
- FastAPI backend for bounded CSV profiling, validated mapping suggestions, deterministic cleaning, validation, and safe downloads.
- Default mock mapping adapter and optional OpenAI-compatible provider that receives metadata only.
- Backend workflow tests, demo inventory data, environment templates, CI, Windows setup instructions, and project progress notes.

### Security and data handling
- Uploaded files are restricted by file size, row count, column count, and extension, kept in memory, and expire after 30 minutes.
- Formula-like CSV export values are neutralized; invalid rows remain in the all-row export.
