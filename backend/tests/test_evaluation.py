from eval.run_eval import GOLDEN_DIR, run_evaluation


def test_golden_evaluation_runs_six_distinct_csv_datasets_offline():
    assert len(list(GOLDEN_DIR.glob("supplier_*.csv"))) == 6
    result = run_evaluation("mock", suite="baseline")
    assert result["performed"] is True
    assert result["synthetic_fixtures"] is True
    assert result["dataset_count"] == 6
    assert len(result["datasets"]) == 6
    assert result["mapping_accuracy"] == 1
    assert result["exact_dataset_mapping_accuracy"] == 1
    assert result["transformation_correctness"] == 1
    assert result["human_review_flags"] == 1
    assert result["quarantined_values"] == 1
    assert result["failures"] == 0
    assert result["failed_cases"] == 0
    difficult_case = result["datasets"][-1]
    assert difficult_case["dataset"] == "supplier_06"
    assert difficult_case["exact_mapping"] is True
    assert difficult_case["mapping_matches"] == difficult_case["mapping_fields"] == 5
    assert difficult_case["transformation_matches"] == difficult_case["transformation_fields"] == 12
    assert difficult_case["human_review_flags"] == 1
    assert difficult_case["quarantined_values"] == 1


def test_supplier_06_typo_suggestion_transforms_expected_value_and_preserves_accounting():
    from app.schemas import ApprovedMapping, MappingColumn
    from app.services.csv_service import parse_csv
    from app.services.mapping import MockMappingProvider
    from app.services.transform import process_frame
    from app.store import store

    path = GOLDEN_DIR / "supplier_06.csv"
    profile = parse_csv(path.read_bytes(), path.name, max_rows=100_000, max_columns=100)
    dataset = store.get_dataset(profile.upload_id)
    assert dataset is not None
    columns = [
        MappingColumn(
            name=column.name,
            inferred_type=column.inferred_type,
            sample_values=column.sample_values,
        )
        for column in profile.columns
    ]
    suggestions = MockMappingProvider().suggest(columns)
    stock = next(item for item in suggestions if item.target_field == "stock")
    assert stock.status == "needs_review"
    assert stock.source_column == "Stok Count"

    processed = process_frame(
        dataset.frame,
        [
            ApprovedMapping(approved=True, target_field=item.target_field, source_column=item.source_column)
            for item in suggestions
            if item.source_column is not None
        ],
    )

    assert processed.cleaned.iloc[0]["stock"] == 7
    assert processed.report["total_rows"] == 2
    assert processed.report["processed_rows"] == 2
    assert processed.report["exported_rows"] == 2
    assert processed.report["accepted_rows"] == 1
    assert processed.report["quarantined_rows"] == 1
    assert processed.report["accepted_rows"] + processed.report["quarantined_rows"] == processed.report["total_rows"]
    assert len(processed.quarantine) == 1
    assert processed.quarantine[0].raw_value == "1,234"
    assert processed.quarantine[0].reason_code == "AMBIGUOUS_NUMERIC"


def test_real_evaluation_without_credentials_is_reported_as_not_performed(monkeypatch):
    from app.config import Settings

    monkeypatch.setattr(
        "eval.run_eval.Settings",
        lambda _env_file: Settings(_env_file=None, ai_api_key=""),
    )
    result = run_evaluation("real")
    assert result["performed"] is False
    assert "not performed" in result["reason"]


def test_missing_prediction_does_not_count_as_an_explicit_null():
    from app.services.mapping import MockMappingProvider
    from eval.run_eval import _equal_value, _evaluate_dataset

    class PartialProvider(MockMappingProvider):
        def suggest(self, columns):
            return [m for m in super().suggest(columns) if m.target_field != "date"]

    result = _evaluate_dataset(GOLDEN_DIR / "challenge_01.csv", PartialProvider())
    assert result["mapping_matches"] == 4
    assert not result["exact_mapping"]
    assert result["failures"] == 1
    assert not _equal_value(None, "None")
