import io
import json
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.schemas import QuarantineEntry
from app.services.transform import write_csv
from app.store import store

router = APIRouter()


@router.get("/api/exports/{process_id}/cleaned.csv")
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


@router.get("/api/exports/{process_id}/validation.json")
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


@router.get("/api/exports/{process_id}/quarantine.json")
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


@router.get("/api/exports/{process_id}/quarantine.csv")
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
