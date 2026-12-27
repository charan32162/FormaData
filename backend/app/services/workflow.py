"""Application rules shared by the local HTTP workflow and internal metadata recording."""
from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from app.schemas import ProcessRequest, ProcessResponse
from app.services.mapping import TARGET_FIELDS
from app.services.transform import process_frame
from app.store import DatasetSession, store


def _preview_value(value: object) -> str | None:
    if pd.isna(value):
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


class InvalidPlan(ValueError):
    pass


def validate_plan(request: ProcessRequest, columns: set[str]) -> None:
    if not any(
        mapping.approved and mapping.target_field == "name" and mapping.source_column
        for mapping in request.mappings
    ):
        raise InvalidPlan("Map a source column to Product name before processing.")
    known_fields = set(TARGET_FIELDS)
    for mapping in request.mappings:
        if mapping.target_field not in known_fields:
            raise InvalidPlan("Unknown target field.")
        if mapping.currency_column and mapping.currency_column not in columns:
            raise InvalidPlan("Unknown currency column.")
        if mapping.source_column not in columns:
            raise InvalidPlan("Unknown source column.")


@dataclass(frozen=True)
class CompletedRun:
    """Bind the exact approved request to its result without extending the HTTP contract."""
    plan: ProcessRequest
    response: ProcessResponse


def process_dataset(dataset: DatasetSession, request: ProcessRequest) -> CompletedRun:
    if request.upload_id != dataset.profile.upload_id:
        raise InvalidPlan("The approved mapping belongs to a different upload.")
    validate_plan(request, set(dataset.frame.columns))
    result = process_frame(dataset.frame, request.mappings)
    result.plan = request.model_copy(deep=True)
    process_id = store.add_processed(result)
    return CompletedRun(plan=result.plan, response=describe(process_id, result, dataset))


def describe(process_id, result, dataset: DatasetSession) -> ProcessResponse:
    original_preview = dataset.profile.preview
    cleaned_preview = []
    for row in result.cleaned.head(8).to_dict(orient="records"):
        cleaned_preview.append(
            {str(key): _preview_value(value) for key, value in row.items()}
        )
    response = ProcessResponse(
        process_id=process_id,
        schema_name="Product Inventory",
        total_rows=int(result.report["total_rows"]),
        processed_rows=int(result.report["processed_rows"]),
        exported_rows=int(result.report["exported_rows"]),
        valid_rows=int(result.report["valid_rows"]),
        invalid_rows=int(result.report["invalid_rows"]),
        quality_score=int(result.report["quality_score"]),
        missing_values=int(result.report["missing_values"]),
        issue_count=len(result.issues),
        quarantine_count=len(result.quarantine),
        accepted_rows=int(result.report["accepted_rows"]),
        quarantined_rows=int(result.report["quarantined_rows"]),
        mapping_coverage=float(result.report["mapping_coverage"]),
        issues=result.issues[:200],
        quarantine=result.quarantine[:200],
        original_preview=original_preview,
        cleaned_preview=cleaned_preview,
        columns=list(result.cleaned.columns),
        currency_warnings=result.report["currency_warnings"],
    )
    return response
