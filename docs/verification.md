# Verification and benchmark evidence

## Local format medians in milliseconds

| Rows | Format | Parse | Profile | Rank | Clean and validate | Export |
|---:|---|---:|---:|---:|---:|---:|
| 1000 | CSV | 4.01 | 10.22 | 0.64 | 10.31 | 6.16 |
| 1000 | JSON | 51.87 | 8.68 | 0.61 | 10.07 | 10.37 |
| 1000 | XLSX | 341.68 | 7.32 | 0.46 | 9.83 | 334.08 |
| 10000 | CSV | 54.04 | 33.08 | 0.72 | 111.56 | 88.21 |
| 10000 | JSON | 587.76 | 26.44 | 0.45 | 117.19 | 145.85 |
| 10000 | XLSX | 4202.7 | 22.49 | 0.51 | 84.57 | 3041.54 |
| 100000 | CSV | 540.33 | 219.3 | 0.68 | 1009.77 | 818.54 |
| 100000 | JSON | 4500.96 | 173.73 | 0.5 | 786.76 | 1083.57 |
| 100000 | XLSX | 39856.15 | 244.3 | 0.5 | 919.75 | 26488.45 |

The Windows Python 3.12 benchmark used three trials per size and format. Five fields repeat on every row and all pass validation. Parse includes table assembly and registration minus measured profile time. Ranking uses prepared profiles. Export serializes that same format in memory. Generation, HTTP transfer and browser rendering are excluded. Cumulative process peak was 176.9 MiB including source generation and libraries. No per-stage allocation claim is implied.

The initial 30-second cooperative workbook guard interrupted the largest trial. After increasing it to 90 seconds, an earlier three-run median for this same workload was 33,487 ms for XLSX parsing and 24,746 ms for export. The final run measured 39,856 ms and 26,488 ms. Coordinate validation and machine load varied, so the slower timings cannot be attributed to one cause. XLSX is substantially slower than CSV. These are local synthetic results.

## One-cell repair medians in milliseconds

| Rows | Browse | Preview | Apply | Restore original |
|---:|---:|---:|---:|---:|
| 1000 | 30.6 | 22.9 | 33.3 | 16.7 |
| 10000 | 14.9 | 110.1 | 116.7 | 18.0 |
| 100000 | 14.6 | 850.0 | 944.7 | 16.0 |

Three separate TestClient processes used four fields, 1% invalid stock, and one correction. Timings include HTTP simulation. Preview and apply revalidate. Restoring the original reuses the original result. Maximum observed process peak was 180.3 MiB. The prior single-run measurements in [Repair Studio](repair-studio.md) are historical and use a different sampling method from these medians.

## Tests and evaluations

The 213-test baseline grew to 235 distinct cases. Pytest runs 175 backend and 30 PostgreSQL cases. The unit command covers four draft tests. The Playwright workflow covers 21 browser scenarios and five template logic cases. Counts exclude repeated runs, dataset checks and mocked routing evaluations. No hardware timings gate CI.

Nine golden datasets matched all 45 mapping decisions and 120 transformed cells. The independent eight-dataset challenge retained 35/40 decisions, 24/29 top-three recall and zero incorrect automatic selections. Goods Detail, Material Ref, Net Each, Free Balance and Snapshot Day remain abstentions. See [ranking methodology](smart-mapping.md).

The [assistant evaluation](ai-assistant.md) passed 54 cases. The integrated run recorded 14.26 ms median offline (51 calls including rejected references) and 14.71 ms median mocked (three calls). No real LLM was called. Evaluation checks selected evidence anchors, with 0/38 incorrect numerical anchors, 6/6 unsupported requests declined and zero extra version writes.

## Reproduce in PowerShell

From the repository root after [installation](../README.md), use a dedicated test shell. For database isolation follow [PostgreSQL tests](migrations.md). For optional Windows working-set output install psutil in the benchmark environment.

```powershell
$env:PATH = (Resolve-Path .venv/Scripts).Path + ";" + $env:PATH
$env:PYTHONPATH = (Resolve-Path backend).Path
$env:AI_PROVIDER = "mock"
$env:AI_API_KEY = ""
python -m pytest backend/tests -q
python backend/eval/run_eval.py --provider mock --suite all
python backend/eval/compare_mapping.py
python backend/eval/assistant_eval.py
python backend/scripts/benchmark_formats.py
1..3 | ForEach-Object { python backend/scripts/benchmark_repairs.py }
Set-Location frontend
npm run test:unit
npx --no-install tsc -b --force
npm run build
npx --no-install playwright install chromium
npm run test:e2e
```

Use the current Node lockfile with npm ci. Regenerate Python pins only after reviewing changes to backend/requirements.in, using `uv pip compile --universal --python-version 3.12 --no-header --no-annotate backend/requirements.in -o backend/requirements.txt`.
