import logging
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.api import assistant, exports, readiness, repairs
from app.config import get_settings
from app.schemas import DatasetProfile, MappingColumn, MappingRecommendations, MappingRequest, ProcessRequest, ProcessResponse
from app.services import workflow
from app.services.csv_service import CsvInputError, sanitize_filename
from app.services.formats import ingest
from app.services.mapping import (
    TARGET_FIELDS,
    MockMappingProvider,
    MappingProviderInvalidResponse,
    MappingProviderUnavailable,
    get_provider,
    validate_recommendations,
)
from app.store import store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("formadata")

settings = get_settings()
DEMO_CSV = Path(__file__).resolve().parents[2] / "demo" / "product_inventory_messy.csv"


app = FastAPI(title=settings.app_name, version="0.3.0")
app.include_router(assistant.router)
app.include_router(readiness.router)
app.include_router(exports.router)
app.include_router(repairs.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "HEAD", "POST"],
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


@app.get("/api/examples/{sample}")
def sample_file(sample: str):
    if sample not in {"supplier.json", "supplier.xlsx"}:
        raise HTTPException(404, "Unknown example.")
    return FileResponse(DEMO_CSV.parent / sample, filename=sample)


@app.post("/api/workbooks")
async def inspect_workbook(file: UploadFile = File(...), sheet: str | None = None, header: int = 1):
    return await receive(file, sheet, header, True)


@app.post("/api/uploads", response_model=DatasetProfile)
async def upload_csv(file: UploadFile = File(...), sheet: str | None = None, header: int = 1):
    return await receive(file, sheet, header, False)


async def receive(file, sheet, header, inspect):
    try:
        filename = sanitize_filename(file.filename or "upload.csv")
        if not filename.lower().endswith((".csv", ".xlsx", ".json")):
            raise HTTPException(status_code=415, detail="Use CSV, macro-free XLSX or JSON. Convert XLS and XLSM first.")
        contents = await file.read(settings.max_upload_bytes + 1)
        if len(contents) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail=f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit.")
        if filename.lower().endswith(".xlsx") and not contents.startswith(b"PK"):
            raise HTTPException(415, "Expected an XLSX archive.")
        profile = await run_in_threadpool(ingest, contents, filename, settings.max_rows, settings.max_columns,
                                          sheet, header, inspect)
        if inspect:
            return profile
        return profile.model_copy(update={"remote_available": settings.ai_provider.lower() == "openai"})
    except HTTPException:
        raise
    except CsvInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await file.close()


@app.head("/api/uploads/{upload_id}")
def upload_active(upload_id: str):
    if store.get_dataset(upload_id) is None:
        raise HTTPException(404, "Upload session expired.")
    return {"active": True}


@app.post("/api/mappings/suggest", response_model=MappingRecommendations)
def suggest_mappings(payload: MappingRequest) -> MappingRecommendations:
    upload_id = payload.upload_id
    dataset = store.get_dataset(upload_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Upload session expired. Upload the file again.")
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
        raise HTTPException(status_code=404, detail="Upload session expired. Upload the file again.")
    try:
        return workflow.process_dataset(dataset, request).response
    except workflow.InvalidPlan as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
