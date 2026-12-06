import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

import pandas as pd

from app.schemas import ApprovedMapping, QuarantineEntry
from app.services.csv_service import safe_export_value
from app.services.mapping import TARGET_FIELDS
from app.store import ProcessedSession

_US_EUROPEAN_GROUPED = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
_AMBIGUOUS_DATE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})(?:\s+.*)?$")


class NumericValueError(ValueError):
    def __init__(self, value: str, reason_code: Literal["INVALID_NUMERIC", "AMBIGUOUS_NUMERIC", "UNSUPPORTED_FORMAT"]):
        self.reason_code = reason_code
        super().__init__(reason_code)


class AmbiguousDateError(ValueError):
    pass


def parse_numeric(value: object) -> Decimal | None:
    """Parse common US/EU formats; reject single-separator three-digit ambiguity.

    With both separators, the rightmost is decimal and the other must group
    thousands in exact groups of three. With one separator and 1-2 trailing
    digits it is decimal. A single separator followed by exactly three digits
    is ambiguous (e.g. 1,234) and is rejected rather than guessed. Repeated
    identical separators are accepted only as valid thousands grouping.
    """
    if value is None or pd.isna(value):
        return None
    raw = str(value).strip()
    if not raw:
        return None
    parenthesized = raw.startswith("(") and raw.endswith(")")
    if parenthesized:
        raw = raw[1:-1].strip()
    sign = ""
    if raw[:1] in "+-":
        sign, raw = raw[0], raw[1:].strip()
    raw = re.sub(r"^\s*[$€£₹]\s*|\s*[$€£₹]\s*$", "", raw, count=1)
    if raw[:1] in "+-":
        if sign or parenthesized:
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        sign, raw = raw[0], raw[1:].strip()
    if re.search(r"\s", raw):
        if not re.fullmatch(r"\d{1,3}(?:\s\d{3})+(?:[.,]\d+)?", raw):
            raise NumericValueError(str(value), "UNSUPPORTED_FORMAT")
        raw = re.sub(r"\s", "", raw)
    if not raw:
        raise NumericValueError(str(value), "INVALID_NUMERIC")
    if parenthesized:
        if sign:
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        sign = "-"
    if not raw or not re.fullmatch(r"[0-9.,]+", raw):
        raise NumericValueError(str(value), "UNSUPPORTED_FORMAT")

    if "," in raw and "." in raw:
        decimal_separator = "," if raw.rfind(",") > raw.rfind(".") else "."
        grouping_separator = "." if decimal_separator == "," else ","
        integer_part, fraction = raw.rsplit(decimal_separator, 1)
        if not fraction.isdigit() or grouping_separator not in integer_part:
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        groups = integer_part.split(grouping_separator)
        if not (1 <= len(groups[0]) <= 3 and groups[0].isdigit()):
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        if any(len(group) != 3 or not group.isdigit() for group in groups[1:]):
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        normalized = "".join(groups) + "." + fraction
    elif "," in raw or "." in raw:
        separator = "," if "," in raw else "."
        pieces = raw.split(separator)
        if len(pieces) > 2:
            if not _US_EUROPEAN_GROUPED.fullmatch(raw) or any(
                not group.isdigit() for group in pieces
            ):
                raise NumericValueError(str(value), "INVALID_NUMERIC")
            normalized = "".join(pieces)
        else:
            integer_part, fraction = pieces
            if not integer_part.isdigit() or not fraction.isdigit():
                raise NumericValueError(str(value), "INVALID_NUMERIC")
            if len(fraction) == 3:
                raise NumericValueError(str(value), "AMBIGUOUS_NUMERIC")
            normalized = integer_part + "." + fraction
    else:
        normalized = raw
    try:
        return Decimal(f"{sign}{normalized}")
    except InvalidOperation as exc:
        raise NumericValueError(str(value), "INVALID_NUMERIC") from exc


def parse_price(value: object) -> Decimal | None:
    return parse_numeric(value)


def parse_stock(value: object) -> int | None:
    parsed = parse_numeric(value)
    if parsed is None:
        return None
    if parsed != parsed.to_integral_value():
        return None
    return int(parsed)


def parse_date(value: object) -> str | None:
    if value is None or pd.isna(value) or not str(value).strip():
        return None
    raw = str(value).strip()
    components = _AMBIGUOUS_DATE.fullmatch(raw)
    if components and int(components[1]) <= 12 and int(components[2]) <= 12:
        raise AmbiguousDateError("AMBIGUOUS_DATE")
    parsed = pd.to_datetime(raw, errors="coerce", format="mixed", dayfirst=False)
    if pd.isna(parsed):
        return None
    return date(parsed.year, parsed.month, parsed.day).isoformat()


def _quarantine(
    row_number: int,
    source_column: str,
    raw_value: object,
    target_field: str,
    reason_code: str,
    explanation: str,
    stage: Literal["mapping", "cleaning", "validation"] = "cleaning",
) -> QuarantineEntry:
    raw = None if raw_value is None or pd.isna(raw_value) else str(raw_value)
    return QuarantineEntry(
        row_number=row_number,
        source_column=source_column,
        raw_value=raw,
        target_field=target_field,
        reason_code=reason_code,  # Pydantic verifies the closed reason set.
        explanation=explanation,
        processing_stage=stage,
    )


def _clean_value(field: str, raw: object) -> tuple[object, str | None, str | None]:
    if field in {"name", "sku"}:
        value = None if raw is None or pd.isna(raw) else str(raw).strip() or None
        return value, None, None
    if field == "price":
        try:
            parsed = parse_price(raw)
        except NumericValueError as exc:
            explanation = (
                "The numeric separators are ambiguous; use an explicit decimal/thousands format."
                if exc.reason_code == "AMBIGUOUS_NUMERIC"
                else "The value is not a supported numeric or currency format."
            )
            return None, exc.reason_code, explanation
        return parsed, None, None
    if field == "stock":
        try:
            parsed = parse_numeric(raw)
        except NumericValueError as exc:
            explanation = (
                "The numeric separators are ambiguous; use an explicit decimal/thousands format."
                if exc.reason_code == "AMBIGUOUS_NUMERIC"
                else "The value is not a supported numeric format."
            )
            return None, exc.reason_code, explanation
        if parsed is None:
            return None, None, None
        if parsed != parsed.to_integral_value():
            return None, "VALIDATION_FAILED", "Stock must be a whole number."
        return int(parsed), None, None
    if field == "date":
        try:
            parsed_date = parse_date(raw)
        except AmbiguousDateError:
            return None, "AMBIGUOUS_DATE", "The date could be month-first or day-first; use an unambiguous format."
        return (parsed_date, None, None) if parsed_date else (
            None,
            "INVALID_DATE",
            "The value is missing or is not a supported date.",
        )
    return None, "INVALID_MAPPING", "The target field is not supported."


def process_frame(frame: pd.DataFrame, mappings: list[ApprovedMapping]) -> ProcessedSession:
    mapped = {
        mapping.target_field: mapping.source_column
        for mapping in mappings
        if mapping.approved and mapping.source_column
    }
    output: dict[str, list[object]] = {field: [] for field in TARGET_FIELDS}
    issues: list[dict[str, int | str]] = []
    quarantine: list[QuarantineEntry] = []
    source_positions = {source: frame.columns.get_loc(source) for source in mapped.values() if source in frame.columns}
    clean_cache: dict[str, dict[str | None, tuple[object, str | None, str | None]]] = {
        field: {} for field in ("price", "stock", "date")
    }
    invalid_row_numbers: set[int] = set()
    for row_number, values in enumerate(frame.itertuples(index=False, name=None), start=1):
        for field in TARGET_FIELDS:
            source = mapped.get(field)
            if source is None:
                output[field].append(None)
                continue
            source_position = source_positions.get(source)
            raw = values[source_position] if source_position is not None else None
            cache_key = None if raw is None or pd.isna(raw) else str(raw)
            field_cache = clean_cache.get(field)
            if field_cache is not None and cache_key in field_cache:
                cleaned, reason, explanation = field_cache[cache_key]
            else:
                cleaned, reason, explanation = _clean_value(field, raw)
                if field_cache is not None and len(field_cache) < 2048:
                    field_cache[cache_key] = (cleaned, reason, explanation)
            if (
                reason is None
                and cleaned is None
                and field in {"price", "stock", "date"}
                and (raw is None or pd.isna(raw) or not str(raw).strip())
            ):
                reason = "INVALID_DATE" if field == "date" else "INVALID_NUMERIC"
                explanation = f"Mapped {field} value is missing."
            if reason:
                quarantine.append(
                    _quarantine(row_number, source or "", raw, field, reason, explanation or "Invalid value.")
                )
                issues.append({"row_number": row_number, "field": field, "message": explanation or "Invalid value."})
                invalid_row_numbers.add(row_number)
            elif field == "name" and cleaned is None:
                quarantine.append(
                    _quarantine(
                        row_number,
                        source or "",
                        raw,
                        field,
                        "MISSING_REQUIRED_VALUE",
                        "Product name is required.",
                        "validation",
                    )
                )
                issues.append({"row_number": row_number, "field": field, "message": "Product name is required."})
                invalid_row_numbers.add(row_number)
            elif field == "price" and isinstance(cleaned, Decimal) and cleaned < 0:
                quarantine.append(
                    _quarantine(row_number, source or "", raw, field, "VALIDATION_FAILED", "Price cannot be negative.", "validation")
                )
                issues.append({"row_number": row_number, "field": field, "message": "Price cannot be negative."})
                cleaned = None
                invalid_row_numbers.add(row_number)
            elif field == "stock" and isinstance(cleaned, int) and cleaned < 0:
                quarantine.append(
                    _quarantine(row_number, source or "", raw, field, "VALIDATION_FAILED", "Stock cannot be negative.", "validation")
                )
                issues.append({"row_number": row_number, "field": field, "message": "Stock cannot be negative."})
                cleaned = None
                invalid_row_numbers.add(row_number)
            output[field].append(cleaned)

    cleaned = pd.DataFrame(output)
    invalid_rows = len(invalid_row_numbers)
    valid_rows = len(frame) - invalid_rows
    mapped_fields = list(mapped)
    missing_values = int(cleaned[mapped_fields].isna().sum().sum()) if mapped_fields else 0
    total_cells = max(len(cleaned) * len(mapped_fields), 1)
    score = round(100 * (1 - missing_values / total_cells))
    return ProcessedSession(
        cleaned=cleaned,
        issues=issues,
        quarantine=quarantine,
        report={
            "total_rows": len(frame),
            "processed_rows": len(cleaned),
            "exported_rows": len(cleaned),
            "valid_rows": valid_rows,
            "accepted_rows": valid_rows,
            "invalid_rows": invalid_rows,
            "quarantined_rows": invalid_rows,
            "quarantine_count": len(quarantine),
            "quality_score": score,
            "missing_values": missing_values,
            "mapping_coverage": len(mapped) / len(TARGET_FIELDS) if TARGET_FIELDS else 1.0,
        },
    )


def export_frame(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.map(safe_export_value)
