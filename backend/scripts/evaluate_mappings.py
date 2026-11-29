"""Run a deterministic, offline golden evaluation of the mock mapping provider."""

import json
import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.schemas import MappingColumn  # noqa: E402
from app.services.mapping import TARGET_FIELDS, MockMappingProvider, validate_recommendations  # noqa: E402

GOLDEN_PATH = BACKEND_ROOT / "evaluation" / "golden_mappings.json"


def evaluate(cases: list[dict[str, Any]]) -> dict[str, Any]:
    provider = MockMappingProvider()
    field_count = 0
    correct_fields = 0
    exact_cases = 0
    expected_pairs: set[tuple[int, str, str]] = set()
    predicted_pairs: set[tuple[int, str, str]] = set()

    for case_number, case in enumerate(cases):
        columns = [MappingColumn.model_validate(column) for column in case["columns"]]
        suggestions = validate_recommendations(
            provider.suggest(columns),
            {column.name for column in columns},
        )
        predicted = {suggestion.target_field: suggestion.source_column for suggestion in suggestions}
        expected = case["expected"]
        if set(expected) != set(TARGET_FIELDS):
            raise ValueError(f"Golden case '{case['name']}' must specify every target field.")
        if predicted == expected:
            exact_cases += 1
        for field in TARGET_FIELDS:
            field_count += 1
            if predicted.get(field) == expected[field]:
                correct_fields += 1
            if expected[field] is not None:
                expected_pairs.add((case_number, field, expected[field]))
            if predicted.get(field) is not None:
                predicted_pairs.add((case_number, field, predicted[field]))

    true_positives = len(expected_pairs & predicted_pairs)
    precision = true_positives / len(predicted_pairs) if predicted_pairs else 1.0
    recall = true_positives / len(expected_pairs) if expected_pairs else 1.0
    return {
        "provider": "mock",
        "mode": "offline",
        "cases": len(cases),
        "field_accuracy": correct_fields / field_count if field_count else 1.0,
        "field_matches": correct_fields,
        "field_total": field_count,
        "exact_case_accuracy": exact_cases / len(cases) if cases else 1.0,
        "exact_cases": exact_cases,
        "mapping_precision": precision,
        "mapping_recall": recall,
    }


def main() -> int:
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    result = evaluate(cases)
    print(f"Offline mapping evaluation ({result['provider']} provider, {result['cases']} cases)")
    print(
        f"Field accuracy: {result['field_matches']}/{result['field_total']} "
        f"({result['field_accuracy']:.1%})"
    )
    print(
        f"Exact-case accuracy: {result['exact_cases']}/{result['cases']} "
        f"({result['exact_case_accuracy']:.1%})"
    )
    print(f"Mapping precision / recall: {result['mapping_precision']:.1%} / {result['mapping_recall']:.1%}")
    return 0 if result["field_accuracy"] >= 0.90 else 1


if __name__ == "__main__":
    raise SystemExit(main())
