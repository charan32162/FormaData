"""Offline HTTP-stage timings for the same synthetic CSV as benchmark_pipeline."""
import argparse
import csv
import io
import json
import logging
import os
import statistics
import time

os.environ.update(AI_PROVIDER="mock", AI_API_KEY="")

from benchmark_pipeline import _csv_for_rows, verify_export
from fastapi.testclient import TestClient

from app.main import app
from app.store import store


def measure(client, rows):
    # Keep cache lifetimes and retained dataset count identical between samples.
    store.datasets.clear()
    store.processed.clear()
    data = _csv_for_rows(rows)
    start = time.perf_counter()
    upload = client.post("/api/uploads", files={"file": ("bench.csv", data, "text/csv")})
    uid = upload.raise_for_status().json()["upload_id"]
    profiled = time.perf_counter()
    body = client.post("/api/mappings/suggest", json={"upload_id": uid}).raise_for_status().json()
    assert body["provider"] == "mock"
    mappings = [
        {"target_field": m["target_field"], "source_column": m["source_column"], "approved": True}
        for m in body["mappings"] if m["source_column"]
    ]
    assert {m["target_field"] for m in mappings} == {"name", "price", "stock", "date"}
    suggested = time.perf_counter()
    result = client.post("/api/process", json={"upload_id": uid, "mappings": mappings}).raise_for_status().json()
    processed = time.perf_counter()
    response = client.get(f"/api/exports/{result['process_id']}/cleaned.csv").raise_for_status()
    end = time.perf_counter()
    verify_export(csv.DictReader(io.StringIO(response.text)), rows)
    assert result["quarantine_count"] == result["issue_count"] == 0
    assert result["accepted_rows"] == result["exported_rows"] == rows
    return {
        "upload_profile": profiled - start, "mapping": suggested - profiled,
        "clean_validate": processed - suggested, "export": end - processed, "total": end - start,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("Use at least three measured runs.")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    report = {}
    with TestClient(app) as client:
        measure(client, 100)
        for size in (1000, 10000, 100000):
            runs = [measure(client, size) for _ in range(args.repeats)]
            report[size] = {
                "seconds": runs,
                "median": {k: statistics.median(r[k] for r in runs) for k in runs[0]},
            }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
