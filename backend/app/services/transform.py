import re
from datetime import date
from math import isfinite

import pandas as pd

from app.schemas import ApprovedMapping
from app.services.mapping import TARGET_FIELDS
from app.services.csv_service import safe_export_value
from app.store import ProcessedSession

CURRENCY_AND_SEPARATORS = re.compile(r"[,$€£₹\s]")


def parse_price(value: object) -> float | None:
    if pd.isna(value):
        return None
    normalized = CURRENCY_AND_SEPARATORS.sub("", str(value).strip())
    if not normalized:
        return None
    try:
        amount = float(normalized)
    except ValueError:
        return None
    return amount if isfinite(amount) and amount >= 0 else None


def parse_stock(value: object) -> int | None:
    if pd.isna(value):
        return None
    normalized = CURRENCY_AND_SEPARATORS.sub("", str(value).strip())
    if not normalized:
        return None
    try:
        number = float(normalized)
    except ValueError:
        return None
    return int(number) if isfinite(number) and number >= 0 and number.is_integer() else None


def parse_date(value: object) -> str | None:
    if pd.isna(value) or not str(value).strip():
        return None
    parsed = pd.to_datetime(str(value).strip(), errors="coerce", format="mixed", dayfirst=False)
    if pd.isna(parsed):
        return None
    return date(parsed.year, parsed.month, parsed.day).isoformat()


def process_frame(frame: pd.DataFrame, mappings: list[ApprovedMapping]) -> ProcessedSession:
    mapped = {
        mapping.target_field: mapping.source_column
        for mapping in mappings
        if mapping.approved and mapping.source_column
    }
    output: dict[str, list[object]] = {field: [] for field in TARGET_FIELDS}
    issues: list[dict[str, int | str]] = []
    for row_number, (_, row) in enumerate(frame.iterrows(), start=1):
        values: dict[str, object] = {}
        for field in TARGET_FIELDS:
            source = mapped.get(field)
            raw = row[source] if source and source in row.index else None
            if field == "product_name":
                value = None if pd.isna(raw) else str(raw).strip() or None
            elif field == "price":
                value = parse_price(raw)
            elif field == "stock":
                value = parse_stock(raw)
            else:
                value = parse_date(raw)
            values[field] = value
            output[field].append(value)

        row_issues: list[tuple[str, str]] = []
        if not values["product_name"]:
            row_issues.append(("product_name", "Product name is required."))
        if mapped.get("price") and values["price"] is None:
            row_issues.append(("price", "Price is missing or not a valid non-negative number."))
        if mapped.get("stock") and values["stock"] is None:
            raw_stock = row[mapped["stock"]]
            message = "Stock cannot be negative." if str(raw_stock).strip().startswith("-") else "Stock must be a non-negative whole number."
            row_issues.append(("stock", message))
        if mapped.get("date") and values["date"] is None:
            row_issues.append(("date", "Date is missing or invalid."))
        for field, message in row_issues:
            issues.append({"row_number": row_number, "field": field, "message": message})

    cleaned = pd.DataFrame(output)
    invalid_numbers = {int(issue["row_number"]) for issue in issues}
    valid_rows = len(frame) - len(invalid_numbers)
    missing_values = int(cleaned.isna().sum().sum())
    total_cells = max(len(cleaned) * len(TARGET_FIELDS), 1)
    score = round(100 * (1 - missing_values / total_cells))
    return ProcessedSession(
        cleaned=cleaned,
        issues=issues,
        report={
            "total_rows": len(frame),
            "valid_rows": valid_rows,
            "invalid_rows": len(invalid_numbers),
            "quality_score": score,
            "missing_values": missing_values,
        },
    )


def export_frame(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.map(safe_export_value)
