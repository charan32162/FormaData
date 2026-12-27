"""Sparse source overlays. Only the original processed frame lives in the session store."""
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.repair_models import Batch, Change, Preview, Suggestion, Version
from app.services.transform import process_frame
from app.store import store


@dataclass
class Revision:
    info: Version
    edits: dict = field(default_factory=dict)
    resolved: frozenset = frozenset()
    changes: tuple = ()
    pending: tuple | None = None


def key(q):
    return q.row_number, q.source_column, q.target_field


def lookup(version, *, latest=False):
    with store.lock:
        store._expire()
        for root_id, root in store.processed.items():
            if not root.plan or (version != root_id and version not in root.history):
                continue
            dataset = store.get_dataset(root.plan.upload_id)
            if dataset is None:
                break
            if not root.history:
                root.history[root_id] = Revision(Version(
                    id=root_id, parent=None, upload_id=root.plan.upload_id, timestamp=root.created_at,
                    remaining=len(root.quarantine), accepted=root.report["accepted_rows"],
                    quality=root.report["quality_score"],
                ))
            if latest and next(reversed(root.history)) != version:
                raise HTTPException(409, "Version changed. Reload the latest result before editing.")
            return root, dataset, root.history[version]
    raise HTTPException(404, "Repair session expired. Upload and process the file again.")


def render(root, dataset, edits):
    overlay = {}
    for (row, column, _), value in edits.items():
        overlay.setdefault(row, {})[column] = value
    return process_frame(dataset.frame, root.plan.mappings, overlay) if edits else root


def export_result(version):
    root, dataset, revision = lookup(version)
    return render(root, dataset, revision.edits)


def suggest(q):
    raw = q.raw_value or ""
    if not raw or len(raw) > 1024:
        return None
    text = raw.strip()
    if q.target_field in ("stock", "price") and q.reason_code in ("INVALID_NUMERIC", "UNSUPPORTED_FORMAT"):
        if re.fullmatch(r"[0-9OoIl.,]+", text) and re.search("[0-9]", text) and re.search("[OoIl]", text):
            proposal = text.translate(str.maketrans("OoIl", "0011"))
            reason = "Possible OCR error"
            evidence = "Digit-like letters in a numeric field. Verify against the supplier file."
        elif re.fullmatch(r"\d+(?:\s+[.,]\s*|[.,]\s+)\d{1,2}", text):
            proposal = re.sub(r"\s", "", text)
            reason, evidence = "Remove spacing", "Spaces around a decimal separator."
        elif q.target_field == "price" and re.fullmatch(r"(USD|EUR|GBP|INR):\s*\d+(?:[.,]\d{1,2})?", text):
            proposal = " ".join(text.replace(":", " ").split())
            reason, evidence = "Currency formatting", "Keep the explicit code and remove its colon."
        else:
            return None
        from app.services.transform import parse_numeric, parse_stock
        try:
            if q.target_field == "stock" and parse_stock(proposal) is None:
                return None
            parse_numeric(re.sub(r"^[A-Z]{3} ", "", proposal))
        except ValueError:
            return None
    elif q.target_field == "date" and re.fullmatch(r"\d{4}\s*[-/.]\s*\d{1,2}\s*[-/.]\s*\d{1,2}", text):
        from app.services.dates import parse_date
        proposal = parse_date(re.sub(r"\s", "", text))
        if not proposal:
            return None
        reason, evidence = "Normalize date", "An explicit four-digit year precedes month and day."
    else:
        return None
    return Suggestion(original=raw, proposal=proposal, reason=reason, evidence=evidence)


def evaluate(root, dataset, base, batch: Batch):
    requested = {e.key: e for e in batch.edits}
    originals = {key(q): q for q in root.quarantine if key(q) in requested}
    if len(originals) != len(requested) or base.resolved.intersection(requested):
        raise HTTPException(422, "Only unresolved cells in this version can be corrected.")
    edits = base.edits.copy()
    for cell, edit in requested.items():
        if not edit.value.strip() or originals[cell].raw_value == edit.value:
            raise HTTPException(422, "Enter a changed, nonblank correction.")
        edits[cell] = edit.value
    result = render(root, dataset, edits)
    remaining = {key(q) for q in result.quarantine}
    resolved = frozenset(key(q) for q in root.quarantine if key(q) not in remaining)
    rejected = remaining.intersection(requested)
    introduced = []
    if len(remaining) + len(resolved) > len(root.quarantine):
        old = {key(q) for q in root.quarantine}
        introduced = [q for q in result.quarantine if key(q) not in old]
    errors = [q for q in result.quarantine if key(q) in rejected]
    preview = Preview(
        preview_id=None if rejected or introduced else str(uuid4()),
        proposed=len(requested), valid=len(requested)-len(rejected), rejected=len(rejected),
        accepted_gain=result.report["accepted_rows"]-base.info.accepted,
        remaining=len(remaining), before=base.info.quality, projected=result.report["quality_score"],
        errors=errors, introduced=introduced,
    )
    return preview, result, edits, resolved


def publish(root, dataset, base, result, edits, resolved, reasons, restored=None):
    # Caller holds the session lock and has rechecked head and expiry.
    if len(root.history) >= 21:
        raise HTTPException(409, "Version limit reached. Export your work before starting again.")
    now = datetime.now(timezone.utc)
    info = Version(id=str(uuid4()), parent=base.info.id, upload_id=base.info.upload_id,
                   timestamp=now, restored_from=restored, remaining=len(result.quarantine),
                   accepted=result.report["accepted_rows"], quality=result.report["quality_score"])
    changes = []
    for cell in sorted(base.edits.keys() | edits.keys()):
        if edits.get(cell) == base.edits.get(cell):
            continue
        row, source, target = cell
        raw = dataset.frame[source].iat[row - 1]
        changes.append(Change(
            row=row, source=source, target=target, value=edits.get(cell, raw),
            previous=base.edits.get(cell, raw), reason=reasons.get(cell, "Restore " + str(restored)),
            version=info.id, timestamp=now, status="restored" if restored else "validated",
        ))
    base.pending = None
    root.history[info.id] = Revision(info, edits, resolved, tuple(changes))
    return info.id
