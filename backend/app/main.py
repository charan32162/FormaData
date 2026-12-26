import io
import json
import logging
import re
from decimal import Decimal
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from app.config import get_settings
from app.schemas import DatasetProfile, MappingColumn, MappingRecommendations, MappingRequest, ProcessRequest, ProcessResponse, QuarantineEntry
from app.services.csv_service import CsvInputError, parse_csv, sanitize_filename
from app.services.mapping import (
    TARGET_FIELDS,
    MockMappingProvider,
    MappingProviderInvalidResponse,
    MappingProviderUnavailable,
    get_provider,
    validate_recommendations,
)
from app.services.transform import process_frame, write_csv
from app.store import store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("formadata")

settings = get_settings()
DEMO_CSV = Path(__file__).resolve().parents[2] / "demo" / "product_inventory_messy.csv"


def _preview_value(value: object) -> str | None:
    if pd.isna(value):
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


app = FastAPI(title=settings.app_name, version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def invalid_request_handler(_request, exc: RequestValidationError) -> JSONResponse:
    logger.warning("Request validation failed (%s issue(s))", len(exc.errors()))
    return JSONResponse(status_code=422, content={"detail": "Request data is invalid."})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/schema")
def schema() -> dict[str, object]:
    return {
        "id": "product_inventory",
        "derived_fields": [{"name": "currency", "from": "price"}],
        "name": "Product Inventory",
        "fields": [{"name": name, "label": label} for name, label in TARGET_FIELDS.items()],
    }


@app.get("/api/examples/supplier.csv")
def example_supplier_csv() -> FileResponse:
    return FileResponse(
        DEMO_CSV,
        media_type="text/csv",
        filename="formadata-sample-supplier.csv",
    )


@app.post("/api/uploads", response_model=DatasetProfile)
async def upload_csv(file: UploadFile = File(...)) -> DatasetProfile:
    try:
        filename = sanitize_filename(file.filename or "upload.csv")
        if not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=415, detail="Only .csv files are supported.")
        contents = await file.read(settings.max_upload_bytes + 1)
        if len(contents) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail=f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit.")
        profile = await run_in_threadpool(parse_csv, contents, filename, settings.max_rows, settings.max_columns)
        return profile.model_copy(update={"remote_available": settings.ai_provider.lower() == "openai"})
    except HTTPException:
        raise
    except CsvInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await file.close()


@app.post("/api/mappings/suggest", response_model=MappingRecommendations)
def suggest_mappings(payload: MappingRequest) -> MappingRecommendations:
    upload_id = payload.upload_id
    dataset = store.get_dataset(upload_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Upload session expired. Upload the CSV again.")
    profile = dataset.profile
    try:
        if settings.ai_provider.lower() == "openai" and not payload.allow_remote:
            provider = MockMappingProvider()
        else:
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
        mapping.approved and mapping.target_field == "name" and mapping.source_column
        for mapping in request.mappings
    ):
        raise HTTPException(status_code=422, detail="Map a source column to Product name before processing.")
    known_fields = set(TARGET_FIELDS)
    for mapping in request.mappings:
        if mapping.target_field not in known_fields:
            raise HTTPException(status_code=422, detail="Unknown target field.")
        if mapping.currency_column and mapping.currency_column not in dataset.frame.columns:
            raise HTTPException(status_code=422, detail="Unknown currency column.")
        if mapping.source_column not in dataset.frame.columns:
            raise HTTPException(status_code=422, detail="Unknown source column.")
    result = process_frame(dataset.frame, request.mappings)
    process_id = store.add_processed(result)
    original_preview = dataset.profile.preview
    cleaned_preview = []
    for row in result.cleaned.head(8).to_dict(orient="records"):
        cleaned_preview.append(
            {str(key): _preview_value(value) for key, value in row.items()}
        )
    return ProcessResponse(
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


@app.get("/api/exports/{process_id}/cleaned.csv")
def export_cleaned(process_id: str) -> StreamingResponse:
    result = store.get_processed(process_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Export session expired. Process the CSV again.")
    output = io.StringIO()
    write_csv(output, result.cleaned.columns, result.cleaned.itertuples(index=False, name=None))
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
        {
            "summary": result.report,
            "issues": result.issues,
            "quarantine": [item.model_dump() for item in result.quarantine],
        },
        ensure_ascii=False,
        indent=2,
    )
    return StreamingResponse(
        iter([body]),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="formadata-validation-report.json"'},
    )


@app.get("/api/exports/{process_id}/quarantine.json")
def export_quarantine(process_id: str) -> StreamingResponse:
    result = store.get_processed(process_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Quarantine session expired. Process the CSV again.")
    body = json.dumps(
        [item.model_dump() for item in result.quarantine],
        ensure_ascii=False,
        indent=2,
    )
    return StreamingResponse(
        iter([body]),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="formadata-quarantine.json"'},
    )


@app.get("/api/exports/{process_id}/quarantine.csv")
def export_quarantine_csv(process_id: str) -> StreamingResponse:
    result = store.get_processed(process_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Quarantine session expired. Process the CSV again.")
    output = io.StringIO()
    columns = tuple(QuarantineEntry.model_fields)
    write_csv(output, columns, (entry.model_dump().values() for entry in result.quarantine))
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="formadata-quarantine.csv"'},
    )
