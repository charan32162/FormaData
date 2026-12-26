"""Evaluate mappings and deterministic transforms against authored supplier fixtures."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings, get_settings  # noqa: E402
from app.schemas import ApprovedMapping, MappingColumn  # noqa: E402
from app.services.csv_service import parse_csv  # noqa: E402
from app.services.mapping import (  # noqa: E402
    MappingProviderInvalidResponse,
    MappingProviderUnavailable,
    MockMappingProvider,
    OpenAICompatibleMappingProvider,
    validate_recommendations,
)
from app.services.transform import process_frame  # noqa: E402
from app.store import store  # noqa: E402

GOLDEN_DIR = BACKEND_ROOT / "eval" / "golden"
TARGETS = ("name", "sku", "price", "stock", "date")
OUTPUT = (*TARGETS, "currency")


def _equal_value(actual: object, expected: object) -> bool:
    if expected is None or actual is None:
        return actual is expected
    if isinstance(expected, (int, float)):
        try:
            return Decimal(str(actual)) == Decimal(str(expected))
        except (InvalidOperation, ValueError):
            return False
    return str(actual) == str(expected)


def _evaluate_dataset(path: Path, provider) -> dict[str, Any]:
    expected = json.loads(path.with_suffix(".expected.json").read_text(encoding="utf-8"))
    profile = parse_csv(path.read_bytes(), path.name, max_rows=100_000, max_columns=100)
    dataset = store.get_dataset(profile.upload_id)
    if dataset is None:
        raise RuntimeError("The in-memory evaluation dataset was unexpectedly unavailable.")
    if len(expected["rows"]) != len(dataset.frame) or any(set(row) != set(OUTPUT) for row in expected["rows"]):
        raise ValueError(f"{path.name}: every row requires a full expected output")
    if set(expected["mapping"]) != set(TARGETS):
        raise ValueError(f"{path.name}: incomplete target labels")
    columns = [
        MappingColumn(
            name=column.name,
            inferred_type=column.inferred_type,
            sample_values=column.sample_values,
        )
        for column in profile.columns
    ]
    try:
        suggestions = validate_recommendations(provider.suggest(columns), set(dataset.frame.columns))
    except (MappingProviderInvalidResponse, MappingProviderUnavailable, ValueError) as exc:
        return {
            "dataset": expected["name"],
            "rows": len(dataset.frame),
            "mapping_matches": 0,
            "mapping_fields": len(TARGETS),
            "exact_mapping": False,
            "transformation_matches": 0,
            "transformation_fields": len(dataset.frame) * len(OUTPUT),
            "transformation_correct": False,
            "human_review_flags": len(TARGETS),
            "quarantined_values": 0,
            "needs_review": 0,
            "unmapped": 0,
            "review_correct": False,
            "quarantine_correct": False,
            "warnings_correct": False,
            "failures": 1,
            "provider_error": type(exc).__name__,
        }
    predicted = {item.target_field: item.source_column for item in suggestions}
    expected_mapping = expected["mapping"]
    field_matches = sum(field in predicted and predicted[field] == expected_mapping[field] for field in TARGETS)
    exact_mapping = field_matches == len(TARGETS)
    review_flags = sum(item.status in {"needs_review", "unmapped"} for item in suggestions)
    approved = [
        ApprovedMapping(approved=True, target_field=field, source_column=source)
        for field, source in predicted.items()
        if source is not None
    ]
    processed = process_frame(dataset.frame, approved)
    actual = processed.cleaned.to_dict(orient="records")
    total = len(expected["rows"]) * len(OUTPUT)
    matches = sum(
        _equal_value(row[field], label[field])
        for row, label in zip(actual, expected["rows"], strict=True)
        for field in OUTPUT
    )
    transformed = matches == total
    needs_review = sorted(s.target_field for s in suggestions if s.status == "needs_review")
    review_correct = needs_review == sorted(expected["needs_review"])
    quarantine = [[q.row_number, q.target_field, q.reason_code] for q in processed.quarantine]
    quarantine_correct = quarantine == expected["quarantine"]
    warnings_correct = processed.report["currency_warnings"] == expected["currency_warnings"]
    return {
        "dataset": expected["name"],
        "rows": len(dataset.frame),
        "mapping_matches": field_matches,
        "mapping_fields": len(TARGETS),
        "exact_mapping": exact_mapping,
        "transformation_matches": matches,
        "transformation_fields": total,
        "transformation_correct": transformed,
        "human_review_flags": review_flags,
        "quarantined_values": len(processed.quarantine),
        "needs_review": len(needs_review),
        "unmapped": sum(s.status == "unmapped" for s in suggestions),
        "review_correct": review_correct,
        "quarantine_correct": quarantine_correct,
        "warnings_correct": warnings_correct,
        "failures": sum(not ok for ok in (
            exact_mapping, transformed, review_correct, quarantine_correct, warnings_correct
        )),
    }


def run_evaluation(mode: str = "mock", suite: str = "all") -> dict[str, Any]:
    if mode not in {"mock", "real"}:
        raise ValueError("Provider mode must be mock or real.")
    settings = get_settings() if mode == "mock" else Settings(_env_file=BACKEND_ROOT / ".env")
    if mode == "real" and not settings.ai_api_key:
        return {
            "provider": "real",
            "performed": False,
            "reason": "AI_API_KEY is not configured; real-provider evaluation was not performed.",
            "datasets": [],
        }
    provider = MockMappingProvider() if mode == "mock" else OpenAICompatibleMappingProvider(settings)
    patterns = {"baseline": "supplier_*.csv", "challenge": "challenge_*.csv", "all": "*.csv"}
    paths = sorted(GOLDEN_DIR.glob(patterns[suite]))
    if not paths:
        raise ValueError("Evaluation requires at least one labeled dataset.")
    results = [_evaluate_dataset(path, provider) for path in paths]
    dataset_count = len(results)
    total_fields = sum(item["mapping_fields"] for item in results)
    total_matches = sum(item["mapping_matches"] for item in results)
    total_transform_fields = sum(item["transformation_fields"] for item in results)
    total_transform_matches = sum(item["transformation_matches"] for item in results)
    return {
        "provider": mode,
        "performed": True,
        "synthetic_fixtures": True,
        "suite": suite,
        "dataset_count": dataset_count,
        "rows": sum(item["rows"] for item in results),
        "mapping_matches": total_matches,
        "mapping_fields": total_fields,
        "transformation_matches": total_transform_matches,
        "transformation_fields": total_transform_fields,
        "review_rate": sum(item["human_review_flags"] for item in results) / total_fields,
        "needs_review": sum(item["needs_review"] for item in results),
        "unmapped": sum(item["unmapped"] for item in results),
        "mapping_accuracy": total_matches / total_fields,
        "exact_dataset_mapping_accuracy": (
            sum(item["exact_mapping"] for item in results) / dataset_count
        ),
        "transformation_correctness": (
            total_transform_matches / total_transform_fields
        ),
        "human_review_flags": sum(item["human_review_flags"] for item in results),
        "quarantined_values": sum(item["quarantined_values"] for item in results),
        "failures": sum(item["failures"] for item in results),
        "failed_cases": sum(item["failures"] > 0 for item in results),
        "datasets": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("mock", "real"), default="mock")
    parser.add_argument("--suite", choices=("all", "baseline", "challenge"), default="all")
    args = parser.parse_args(argv)
    result = run_evaluation(args.provider, args.suite)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(bool(result.get("failures")))


if __name__ == "__main__":
    raise SystemExit(main())
