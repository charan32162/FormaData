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


def _equal_value(actual: object, expected: object) -> bool:
    if expected is None:
        return actual is None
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
            "transformation_fields": len(TARGETS),
            "transformation_correct": False,
            "human_review_flags": len(TARGETS),
            "quarantined_values": 0,
            "failures": 2,
            "provider_error": type(exc).__name__,
        }
    predicted = {item.target_field: item.source_column for item in suggestions}
    expected_mapping = expected["mapping"]
    field_matches = sum(predicted.get(field) == expected_mapping.get(field) for field in TARGETS)
    exact_mapping = all(predicted.get(field) == expected_mapping.get(field) for field in TARGETS)
    review_flags = sum(item.status in {"needs_review", "unmapped"} for item in suggestions)
    approved = [
        ApprovedMapping(target_field=field, source_column=source)
        for field, source in predicted.items()
        if source is not None
    ]
    processed = process_frame(dataset.frame, approved)
    actual_row = processed.cleaned.iloc[0].to_dict()
    expected_row = expected["representative_row"]
    transform_matches = sum(
        _equal_value(actual_row.get(field), expected_row.get(field))
        for field in TARGETS
    )
    transformed = transform_matches == len(TARGETS)
    return {
        "dataset": expected["name"],
        "rows": len(dataset.frame),
        "mapping_matches": field_matches,
        "mapping_fields": len(TARGETS),
        "exact_mapping": exact_mapping,
        "transformation_matches": transform_matches,
        "transformation_fields": len(TARGETS),
        "transformation_correct": transformed,
        "human_review_flags": review_flags,
        "quarantined_values": len(processed.quarantine),
        "failures": int(not exact_mapping) + int(not transformed),
    }


def run_evaluation(mode: str = "mock") -> dict[str, Any]:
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
    results = [_evaluate_dataset(path, provider) for path in sorted(GOLDEN_DIR.glob("supplier_*.csv"))]
    dataset_count = len(results)
    total_fields = sum(item["mapping_fields"] for item in results)
    total_matches = sum(item["mapping_matches"] for item in results)
    total_transform_fields = sum(item["transformation_fields"] for item in results)
    total_transform_matches = sum(item["transformation_matches"] for item in results)
    return {
        "provider": mode,
        "performed": True,
        "synthetic_fixtures": True,
        "dataset_count": dataset_count,
        "mapping_accuracy": total_matches / total_fields if total_fields else 1.0,
        "exact_dataset_mapping_accuracy": (
            sum(item["exact_mapping"] for item in results) / dataset_count if dataset_count else 1.0
        ),
        "transformation_correctness": (
            total_transform_matches / total_transform_fields if total_transform_fields else 1.0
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
    args = parser.parse_args(argv)
    result = run_evaluation(args.provider)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
