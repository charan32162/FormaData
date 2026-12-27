# Phase A performance evidence

Measured locally on Windows, AMD Ryzen 5 5600U (12 logical processors), CPython 3.12.14, pandas 2.3.3, NumPy 2.5.5, FastAPI 0.168.5, httpx 0.29.0. The baseline application was unchanged at `4bfa0f9`. Both revisions used the same machine, environment, mock mode, inputs and timing boundaries. The current service benchmark supplies explicit approvals and calls the shared CSV writer. Both current runners validate the exact six-field output of every record after timing. No remote provider or human review time is included.

## API workflow

Median seconds over three runs at each size. Each pair shows before → after. The total is the median of measured whole runs. Stage medians need not sum to it.

| Rows | Upload + profile | Suggest mapping | Clean + validate | Download CSV | Whole workflow | Change |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 0.105151 → 0.015812 | 0.092750 → 0.006022 | 0.020104 → 0.015825 | 0.016631 → 0.012358 | 0.236019 → 0.049489 | -79.0% |
| 10,000 | 0.808453 → 0.052161 | 0.741380 → 0.005862 | 0.088842 → 0.071952 | 0.073528 → 0.065155 | 1.765600 → 0.195131 | -88.9% |
| 100,000 | 7.793915 → 0.449071 | 6.744111 → 0.006854 | 0.755441 → 0.642044 | 0.644388 → 0.555798 | 16.327425 → 1.696010 | -89.6% |

[Before samples](benchmarks/before-api.json) · [After samples](benchmarks/after-api.json) · [Runner](../backend/scripts/benchmark_workflow.py)

The new runner starts a FastAPI TestClient, warms up with 100 rows and clears the process-local test store before each sample. Each run includes multipart upload, profiling, local suggestions, creation of the explicit mapping request, processing and a cleaned CSV download. The baseline runner checked the downloaded row count after timing. No network transit, browser rendering, disk write or quarantine download is timed. For the historical API baseline, use the workflow runner in a checkout at 4bfa0f9 with its original benchmark_pipeline module. Import only _csv_for_rows from that module and replace the verify_export call with a count of csv.DictReader records equal to rows. That revision exported five fields. Use the unmodified baseline service runner for the direct measurements. The initial audit’s single API timing used a different protocol and is excluded from these medians.

## Original service benchmark

Median seconds from three fresh Python invocations. The total is the median of each run’s summed stages using the original script’s rounded numbers. The service benchmark directly supplies known mappings and writes CSV to memory.

| Rows | Parse + profile | Clean + validate | CSV serialization | Sum per run | Total change |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 0.0972 → 0.0160 | 0.0112 → 0.0113 | 0.0103 → 0.0058 | 0.1187 → 0.0328 | -72.4% |
| 10,000 | 0.6869 → 0.0481 | 0.0767 → 0.0578 | 0.0641 → 0.0538 | 0.8243 → 0.1628 | -80.2% |
| 100,000 | 6.9688 → 0.4434 | 0.7024 → 0.6043 | 0.6363 → 0.5622 | 8.3056 → 1.7832 | -78.5% |

[Before samples](benchmarks/before-pipeline.json) · [After samples](benchmarks/after-pipeline.json) · [Runner](../backend/scripts/benchmark_pipeline.py)

**Regressions and variability.** Cleaning and validation at 1,000 rows increased by 0.1 ms (+0.9%). An intermediate revision copied the frame during serialization and showed a 100,000-row standalone export median of 0.9497 s. The final writer formats each row directly, retaining formula checks, exact numbers and explicit CRLF quoting. Its median was 0.5622 s versus 0.6363 s at baseline. Local load varies across runs, so the difference cannot be attributed entirely to the implementation.

## Interpretation and reproduction

The suggestion request used to re-profile the frame. It now reads the session profile. The uploader uses one strict CSV reader and bounded type hints instead of full-column mixed date parsing. Exact missing counts, duplicate checks, field validation and row reconciliation still cover the whole input. Cleaning and validation share one traversal and caches, so timings are combined. Splitting them would change the measured implementation.

The fixtures contain 30,915, 318,915 and 3,288,915 bytes. Every row has a distinct product label but repeats the same date, price and stock. The 2,048-entry cleaning caches favor this workload. These are local observations subject to load and timing noise. No peak memory, throughput under concurrency, worst-case invalid rows, high-cardinality production mix or p95 claim is made.

```powershell
python backend/scripts/benchmark_workflow.py --repeats 3
1..3 | ForEach-Object { python backend/scripts/benchmark_pipeline.py }
```
