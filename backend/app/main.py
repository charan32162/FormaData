import csv
import io
import json
import logging
import re

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.schemas import DatasetProfile, MappingColumn, MappingRecommendations, ProcessRequest, ProcessResponse
from app.services.csv_service import CsvInputError, build_profile, parse_csv, sanitize_filename
from app.services.mapping import (
    TARGET_FIELDS,
    MappingProviderInvalidResponse,
    MappingProviderUnavailable,
    get_provider,
    validate_recommendations,
)
from app.services.transform import export_frame, process_frame
from app.store import store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("formadata")

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/schema")
def schema() -> dict[str, object]:
    return {
        "id": "product_inventory",
        "name": "Product Inventory",
        "fields": [{"name": name, "label": label} for name, label in TARGET_FIELDS.items()],
    }


@app.post("/api/uploads", response_model=DatasetProfile)
async def upload_csv(file: UploadFile = File(...)) -> DatasetProfile:
    try:
        filename = sanitize_filename(file.filename or "upload.csv")
        if not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=415, detail="Only .csv files are supported.")
        contents = await file.read(settings.max_upload_bytes + 1)
        if len(contents) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail=f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit.")
        return parse_csv(contents, filename, settings.max_rows, settings.max_columns)
    except HTTPException:
        raise
    except CsvInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await file.close()


@app.post("/api/mappings/suggest", response_model=MappingRecommendations)
def suggest_mappings(payload: dict[str, str]) -> MappingRecommendations:
    upload_id = payload.get("upload_id", "")
    dataset = store.get_dataset(upload_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Upload session expired. Upload the CSV again.")
    profile = build_profile(upload_id, dataset.frame, dataset.filename)
    try:
        provider = get_provider()
        safe_columns = [
            MappingColumn(
                name=column.name,
                inferred_type=column.inferred_type,
                sample_values=column.sample_values,
            )
            for column in profile.columns
        ]
        suggestions = provider.suggest(safe_columns)
        validated = validate_recommendations(suggestions, set(dataset.frame.columns))
    except MappingProviderInvalidResponse as exc:
        logger.warning("Mapping provider response invalid (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="The mapping provider returned an invalid response. Try again.") from exc
    except MappingProviderUnavailable as exc:
        logger.warning("Mapping provider unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Mapping suggestions are unavailable right now. You can still map fields manually.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        logger.warning("Mapping response rejected (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="The mapping provider returned an invalid response. Try again.") from exc
    except Exception as exc:
        logger.warning("Mapping provider failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Mapping suggestions are unavailable right now. You can still map fields manually.") from exc
    return MappingRecommendations(
        mappings=validated,
        provider=provider.name,
        note="Suggestions are not guarantees. Review every field before approving.",
    )


@app.post("/api/process", response_model=ProcessResponse)
def process_dataset(request: ProcessRequest) -> ProcessResponse:
    dataset = store.get_dataset(request.upload_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Upload session expired. Upload the CSV again.")
    if not any(
        mapping.approved and mapping.target_field == "product_name" and mapping.source_column
        for mapping in request.mappings
    ):
        raise HTTPException(status_code=422, detail="Map a source column to Product name before processing.")
    known_fields = set(TARGET_FIELDS)
    for mapping in request.mappings:
        if mapping.target_field not in known_fields:
            raise HTTPException(status_code=422, detail=f"Unknown target field '{mapping.target_field}'.")
        if mapping.source_column and mapping.source_column not in dataset.frame.columns:
            raise HTTPException(status_code=422, detail=f"Unknown source column '{mapping.source_column}'.")
    result = process_frame(dataset.frame, request.mappings)
    process_id = store.add_processed(result)
    original_preview = [
        {str(key): None if pd.isna(value) else str(value)[:500] for key, value in row.items()}
        for row in dataset.frame.head(8).to_dict(orient="records")
    ]
    cleaned_preview = []
    for row in result.cleaned.head(8).to_dict(orient="records"):
        cleaned_preview.append(
            {
                str(key): None if pd.isna(value) else value.item() if hasattr(value, "item") else value
                for key, value in row.items()
            }
        )
    return ProcessResponse(
        process_id=process_id,
        schema_name="Product Inventory",
        total_rows=int(result.report["total_rows"]),
        valid_rows=int(result.report["valid_rows"]),
        invalid_rows=int(result.report["invalid_rows"]),
        quality_score=int(result.report["quality_score"]),
        missing_values=int(result.report["missing_values"]),
        issue_count=len(result.issues),
        issues=result.issues[:200],
        original_preview=original_preview,
        cleaned_preview=cleaned_preview,
        columns=list(result.cleaned.columns),
    )


@app.get("/api/exports/{process_id}/cleaned.csv")
def export_cleaned(process_id: str) -> StreamingResponse:
    result = store.get_processed(process_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Export session expired. Process the CSV again.")
    output = io.StringIO()
    export_frame(result.cleaned).to_csv(output, index=False, quoting=csv.QUOTE_MINIMAL)
    safe_id = re.sub(r"[^a-zA-Z0-9-]", "", process_id)[:12]
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="formadata-cleaned-{safe_id}.csv"'},
    )


@app.get("/api/exports/{process_id}/validation.json")
def export_validation(process_id: str) -> StreamingResponse:
    result = store.get_processed(process_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Report session expired. Process the CSV again.")
    body = json.dumps(
        {"summary": result.report, "issues": result.issues},
        ensure_ascii=False,
        indent=2,
    )
    return StreamingResponse(
        iter([body]),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="formadata-validation-report.json"'},
    )
