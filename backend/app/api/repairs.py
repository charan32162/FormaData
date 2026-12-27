import io
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from fastapi.routing import APIRoute

from app.repair_models import Apply, Batch, Change, Issue, Page, Preview, Restore, Version
from app.schemas import ProcessResponse
from app.services.repairs import evaluate, key, lookup, publish, render, suggest
from app.services.transform import write_csv
from app.services.workflow import describe
from app.store import store


class LimitedRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def limited(request: Request):
            if request.method == "POST":
                size = request.headers.get("content-length", "")
                if not size.isascii() or not size.isdigit() or len(size) > 6 or int(size) > 262144:
                    raise HTTPException(413, "Repair requests require a known length up to 256 KiB.")
            return await handler(request)

        return limited


router = APIRouter(prefix="/api/repairs/{version}", route_class=LimitedRoute)


@router.get("/issues")
def issues(version: UUID, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
           search: str = Query("", max_length=255), column: str = Query("", max_length=255),
           error: str = Query("", max_length=64),
           status: Literal["all", "remaining", "resolved"] = "all") -> Page:
    root, _, rev = lookup(str(version))
    items, columns, errors = [], set(), set()
    total = 0
    term = search.casefold()
    for q in root.quarantine:
        columns.add(q.source_column)
        errors.add(q.reason_code)
        resolved = key(q) in rev.resolved
        if status != "all" and resolved != (status == "resolved"):
            continue
        if column and q.source_column != column or error and q.reason_code != error:
            continue
        if term and term not in f"{q.row_number} {q.raw_value} {q.source_column} {q.reason_code}".casefold():
            continue
        if offset <= total < offset + limit:
            items.append(Issue(**q.model_dump(), resolved=resolved, corrected=rev.edits.get(key(q)),
                               suggestion=None if resolved else suggest(q)))
        total += 1
    return Page(items=items, total=total, columns=sorted(columns), errors=sorted(errors))


@router.get("/versions")
def versions(version: UUID) -> list[Version]:
    with store.lock:
        root, _, _ = lookup(str(version))
        return [v.info for v in root.history.values()]


@router.get("/result")
def result_for(version: UUID) -> ProcessResponse:
    root, dataset, rev = lookup(str(version))
    return describe(str(version), render(root, dataset, rev.edits), dataset)


@router.post("/preview")
def preview(version: UUID, batch: Batch) -> Preview:
    root, dataset, base = lookup(str(version), latest=True)
    impact, *_ = evaluate(root, dataset, base, batch)
    with store.lock:
        lookup(str(version), latest=True)
        base.pending = (impact.preview_id, batch.edits) if impact.preview_id else None
    return impact


@router.post("/apply")
def apply(version: UUID, batch: Apply) -> ProcessResponse:
    root, dataset, base = lookup(str(version), latest=True)
    if not batch.approved:
        raise HTTPException(422, "Explicit approval required.")
    expected = (str(batch.preview_id), batch.edits)
    if base.pending != expected:
        raise HTTPException(409, "Preview this exact batch again.")
    impact, result, edits, resolved = evaluate(root, dataset, base, batch)
    with store.lock:
        lookup(str(version), latest=True)
        if base.pending != expected or not impact.preview_id:
            raise HTTPException(409, "Preview is no longer valid.")
        new = publish(root, dataset, base, result, edits, resolved, {e.key: e.reason for e in batch.edits})
    return describe(new, result, dataset)


@router.post("/restore")
def restore(version: UUID, request: Restore) -> ProcessResponse:
    root, dataset, base = lookup(str(version), latest=True)
    target = root.history.get(str(request.version))
    if not target or target is base or not request.approved:
        raise HTTPException(422, "Choose and approve an earlier version of this result.")
    result = render(root, dataset, target.edits)
    with store.lock:
        lookup(str(version), latest=True)
        new = publish(root, dataset, base, result, target.edits, target.resolved, {}, target.info.id)
    return describe(new, result, dataset)


@router.get("/report.json")
def download_report(version: UUID, response: Response) -> list[Change]:
    response.headers["Content-Disposition"] = "attachment; filename=corrections.json"
    return report(version)


def report(version: UUID) -> list[Change]:
    with store.lock:
        root, _, _ = lookup(str(version))
        rows = []
        for ident, revision in root.history.items():
            rows.extend(revision.changes)
            if ident == str(version):
                break
        return rows


@router.get("/report.csv")
def report_csv(version: UUID) -> Response:
    out = io.StringIO()
    write_csv(out, Change.model_fields, (row.model_dump(mode="json").values() for row in report(version)))
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=corrections.csv"})
