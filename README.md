# FormaData — AI-Assisted Data Quality & Standardization Platform

[![CI](https://github.com/charan32162/FormaData/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/charan32162/FormaData/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-306998)
![FastAPI](https://img.shields.io/badge/FastAPI-API-008878)
![React](https://img.shields.io/badge/React-TypeScript-2955cb)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791)

Suppliers send the same inventory under different headers, currencies and date conventions. FormaData turns CSV, Excel and JSON into one reviewed inventory schema. It keeps rejected values traceable, shows what a correction would change and lets the reviewer restore earlier results.

![Current quality dashboard for synthetic inventory](docs/images/dashboard-light-1440.png)

[Try the demo](docs/demo-guide.md) · [Screenshots](docs/gallery.md) · [Architecture](docs/architecture.md) · [API](docs/api.md) · [Verification](docs/verification.md)

## From supplier file to reviewed export

| Step | What the reviewer sees |
|---|---|
| Import | [CSV, XLSX or flat JSON](docs/formats.md). Select a worksheet and header row explicitly. Inspect types, blanks, duplicates and sample rows. |
| Map | [Up to three candidates](docs/smart-mapping.md) per field with reasons and warnings. Choose whether purchase price or selling price belongs in the output. |
| Reuse | [Browser-local templates](docs/templates.md) surface missing, reordered, new or changed columns. Review and approve each run. |
| Validate | Python checks every mapped row. The cleaned export keeps all records, with rejected cells blank. Quarantine preserves the original evidence. |
| Repair | [Preview drafts](docs/repair-studio.md), check acceptance and completeness, then confirm. Download the updated CSV, XLSX or JSON and a correction report. |
| Explain | Ask the [Data Quality Assistant](docs/ai-assistant.md) about missing values, rejected prices or changes after a repair. Each answer identifies its processing version. |

**Try it with [supplier.xlsx](demo/supplier.xlsx).** Select Inventory and approve all five fields. Four of six rows need review. Correcting all four issues in row 2 moves completeness from 70% to 83% and accepted rows from two to three. Restore the first version to reproduce the starting state.

![Evidence for the current processing version](docs/images/assistant-dark-1440.png)

## Architecture

```mermaid
flowchart LR
    UI[React and TypeScript] --> API[FastAPI]
    UI <--> T[Browser templates]
    API --> I[CSV / XLSX / JSON]
    I --> P[Profile and rank mappings]
    P --> H[Human approval]
    H --> V[Validate and quarantine]
    V --> S[Temporary version store]
    S --> E[Exports and reports]
    S --> R[Correction preview]
    R -->|Approved batch| V
    S --> A[Read-only assistant]
    C[Trusted internal caller] --> D[SQLAlchemy repositories]
    D --> DB[(PostgreSQL)]
```

Python 3.12, pandas, Decimal, openpyxl and Pydantic implement the data path. React, TypeScript, Vite and Playwright cover the interface. PostgreSQL 16, SQLAlchemy and Alembic provide a separate [metadata foundation and ER diagram](docs/database-design.md). The browser workflow uses one in-memory API process.

Local ranking and question routing use deterministic rules. Optional OpenAI-compatible calls require backend configuration and explicit consent. Assistant routing accepts only a structured category. Python supplies the facts. No trained local model or real-provider accuracy is claimed.

## Verification snapshot

| Check | Result |
|---|---:|
| Distinct automated tests | 235 |
| Backend / PostgreSQL / frontend units / browser / template logic | 175 / 30 / 4 / 21 / 5 |
| Golden mapping decisions / transformed cells | 45/45 · 120/120 |
| Held-out decisions / top-three recall | 35/40 · 24/29 |
| Synthetic assistant checks | 54/54 including 3 mocked provider cases |

Five regional mapping decisions remain unresolved. On the synthetic challenge set there were zero incorrect automatic selections. These small fixtures do not estimate real-world accuracy. At 100,000 repeated rows, local median parsing took 0.54 s for CSV, 4.50 s for JSON and 39.86 s for Excel. See [measurements, methodology and limits](docs/verification.md).

## Run locally with PowerShell

Use Python 3.12 and Node.js 24. Clone the repository and run these commands from its root. No API key or database is required for the browser workflow.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:AI_PROVIDER = "mock"
$env:AI_API_KEY = ""
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open another PowerShell terminal at the repository root.

```powershell
Set-Location frontend
npm ci
npm run dev -- --host localhost
```

Open [the workspace](http://localhost:5173) and [local API reference](http://127.0.0.1:8000/docs). Package installation requires network access or a populated cache.

### Optional Docker setup

For the database-backed readiness check, stop the host API first. Set a private `FORMADATA_DB_PASSWORD` as described in [environment setup](docs/environment.md). Use a new local database for first setup.

```powershell
docker compose --profile app config --quiet
docker compose up -d --wait postgres
docker compose --profile app build backend
docker compose --profile app run --rm backend python -m alembic upgrade head
docker compose --profile app up -d --wait
Invoke-RestMethod http://127.0.0.1:8000/api/ready
```

The UI still runs through Vite. See [migration tests](docs/migrations.md), [test commands](docs/verification.md) and [troubleshooting](docs/troubleshooting.md).

## Privacy and limits

Use on a trusted local machine. There is no authentication, tenant isolation or public deployment. Uploads and results expire independently after 30 minutes by default, can be evicted and disappear on restart. Keep the original file and download outputs promptly. Templates remain in the browser profile. The database does not restore browser jobs. Remote mapping can disclose headers and samples. Remote question routing sends the question. See [security](docs/security.md).

Inputs are limited to 10 MiB, 100,000 data rows, 100 columns and 600,000 data cells. XLS, macros, formulas and nested JSON are unsupported. The inventory schema is fixed. There is no exchange-rate conversion. Large files require memory and time for revalidation.

[Engineering decisions](docs/decisions.md) · [Changelog](CHANGELOG.md) · [Development log](docs/final-development-progress.md)
