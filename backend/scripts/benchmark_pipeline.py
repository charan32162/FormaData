"""Measure CSV profiling, cleaning/validation, and CSV export at practical sizes."""

from __future__ import annotations

import csv
import io
import json
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.schemas import ApprovedMapping  # noqa: E402
from app.services.csv_service import parse_csv  # noqa: E402
from app.services.transform import process_frame, write_csv  # noqa: E402
from app.store import store  # noqa: E402


def _csv_for_rows(row_count: int) -> bytes:
    rows = ["Product,Price,Stock,Date"]
    rows.extend(
        f"Product {index},12.50,8,2024-01-03"
        for index in range(row_count)
    )
    return ("\n".join(rows) + "\n").encode("utf-8")


def verify_export(records, row_count: int) -> None:
    """Compare every synthetic row outside the timed stages."""
    for index, row in zip(range(row_count), records, strict=True):
        assert row == {
            "name": f"Product {index}", "sku": "", "price": "12.50",
            "stock": "8", "date": "2024-01-03", "currency": "",
        }


def benchmark(row_count: int) -> dict[str, int | float]:
    csv_bytes = _csv_for_rows(row_count)
    start = time.perf_counter()
    profile = parse_csv(csv_bytes, "benchmark.csv", max_rows=100_000, max_columns=100)
    profiling_seconds = time.perf_counter() - start

    dataset = store.get_dataset(profile.upload_id)
    if dataset is None:
        raise RuntimeError("The benchmark upload was unexpectedly unavailable.")
    mappings = [
        ApprovedMapping(approved=True, target_field="name", source_column="Product"),
        ApprovedMapping(approved=True, target_field="price", source_column="Price"),
        ApprovedMapping(approved=True, target_field="stock", source_column="Stock"),
        ApprovedMapping(approved=True, target_field="date", source_column="Date"),
    ]
    start = time.perf_counter()
    processed = process_frame(dataset.frame, mappings)
    cleaning_validation_seconds = time.perf_counter() - start

    output = io.StringIO()
    start = time.perf_counter()
    write_csv(output, processed.cleaned.columns, processed.cleaned.itertuples(index=False, name=None))
    export_seconds = time.perf_counter() - start
    output.seek(0)
    verify_export(csv.DictReader(output), row_count)
    assert processed.report["accepted_rows"] == processed.report["exported_rows"] == row_count
    assert not processed.quarantine
    return {
        "rows": row_count,
        "input_bytes": len(csv_bytes),
        "profiling_seconds": round(profiling_seconds, 4),
        "cleaning_validation_seconds": round(cleaning_validation_seconds, 4),
        "export_seconds": round(export_seconds, 4),
        "exported_rows": processed.report["exported_rows"],
    }


if __name__ == "__main__":
    print(json.dumps([benchmark(size) for size in (1_000, 10_000, 100_000)], indent=2))
