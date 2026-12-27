import csv
import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Literal, TextIO

import pandas as pd

from app.schemas import ApprovedMapping, QuarantineEntry
from app.services.csv_service import safe_export_value
from app.services.dates import AmbiguousDateError, parse_date
from app.services.mapping import TARGET_FIELDS, normalize_header
from app.store import ProcessedSession

_US_EUROPEAN_GROUPED = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
MAX_STOCK = 2**63 - 1
_CURRENCY = re.compile(r"(?<![A-Za-z])(?:USD|EUR|INR|GBP|CAD|AUD|NZD|SGD|HKD|JPY|CNY|CHF)(?![A-Za-z])|[$€£₹]", re.I)
_SYMBOLS = {"€": "EUR", "₹": "INR"}
_COMPATIBLE = {"$": {"USD", "CAD", "AUD", "NZD", "SGD", "HKD"}, "£": {"GBP"}}


def _units(text: str) -> set[str]:
    return {_SYMBOLS.get(m.upper(), m.upper()) for m in _CURRENCY.findall(text)}


def _money(raw: str, header_units: set[str]) -> tuple[str, str | None]:
    """Use only explicit currency evidence. Conflicting metadata is quarantined."""
    units = header_units | _units(raw)
    for symbol, codes in _COMPATIBLE.items():
        if symbol in units and units & codes:
            units.remove(symbol)
    if len(units) > 1:
        raise ValueError("Conflicting price currencies")
    # Remove an ISO prefix or suffix, never a marker between digits.
    amount = raw.strip()
    marker = _CURRENCY.search(amount)
    if marker and marker.group().isalpha():
        if marker.start() == 0:
            amount = amount[marker.end():].strip()
        elif marker.end() == len(amount):
            amount = amount[:marker.start()].strip()
    return amount, next(iter(units), None)


class NumericValueError(ValueError):
    def __init__(self, value: str, reason_code: Literal["INVALID_NUMERIC", "AMBIGUOUS_NUMERIC", "UNSUPPORTED_FORMAT"]):
        self.reason_code = reason_code
        super().__init__(reason_code)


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
    if raw and raw[0] in "+-":
        sign, raw = raw[0], raw[1:].strip()
    if raw and raw[0] in "$€£₹":
        raw = raw[1:].strip()
    elif raw and raw[-1] in "$€£₹":
        raw = raw[:-1].strip()
    if raw and raw[0] in "+-":
        if sign or parenthesized:
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        sign, raw = raw[0], raw[1:].strip()
    if re.search(r"\s", raw):
        if not re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?", raw):
            raise NumericValueError(str(value), "UNSUPPORTED_FORMAT")
        raw = re.sub(r"\s", "", raw)
    if not raw:
        raise NumericValueError(str(value), "INVALID_NUMERIC")
    if parenthesized:
        if sign:
            raise NumericValueError(str(value), "INVALID_NUMERIC")
        sign = "-"
    if not re.fullmatch(r"[0-9.,]+", raw):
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
    if _CURRENCY.search(str(value)):
        raise NumericValueError(str(value), "UNSUPPORTED_FORMAT")
    parsed = parse_numeric(value)
    if parsed is None or parsed != parsed.to_integral_value() or parsed.copy_abs() > MAX_STOCK:
        return None
    return int(parsed)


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
        if _CURRENCY.search(str(raw)):
            return None, "UNSUPPORTED_FORMAT", "Stock cannot have a currency."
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
        if parsed.copy_abs() > MAX_STOCK:
            return None, "VALIDATION_FAILED", f"Stock must be between 0 and {MAX_STOCK}."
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


def _clean_price(raw: str | None, header_units: set[str], companion: str) -> tuple[object, str | None, str | None, str | None]:
    if not raw or not raw.strip():
        return None, "INVALID_NUMERIC", "Mapped price value is missing.", None
    units = header_units
    if companion:
        if not _CURRENCY.fullmatch(companion):
            return None, "CURRENCY_CONFLICT", "Unsupported currency in the selected column.", None
        units = units | _units(companion)
    try:
        amount, unit = _money(raw, units)
    except ValueError:
        return None, "CURRENCY_CONFLICT", "Conflicting price currencies.", None
    cleaned, reason, explanation = _clean_value("price", amount)
    if cleaned is None and reason is None:
        return None, "INVALID_NUMERIC", "A currency requires a numeric amount.", None
    return cleaned, reason, explanation, unit


def process_frame(frame: pd.DataFrame, mappings: list[ApprovedMapping],
                  edits: dict[int, dict[str, str]] | None = None) -> ProcessedSession:
    mapped = {
        mapping.target_field: mapping.source_column
        for mapping in mappings
        if mapping.approved and mapping.source_column
    }
    output: dict[str, list[object]] = {field: [] for field in TARGET_FIELDS}
    output["currency"] = []
    price_header = mapped.get("price", "")
    header_units = _units(price_header) | _units(normalize_header(price_header))
    currency_source = next((m.currency_column for m in mappings if m.target_field == "price"), None)
    currency_pos = frame.columns.get_loc(currency_source) if currency_source else None
    observed_units: set[str | None] = set()
    issues: list[dict[str, int | str]] = []
    quarantine: list[QuarantineEntry] = []
    source_positions = {source: frame.columns.get_loc(source) for source in mapped.values() if source in frame.columns}
    clean_cache: dict[str, dict[object, tuple[object, str | None, str | None, str | None]]] = {
        field: {} for field in ("price", "stock", "date")
    }
    invalid_row_numbers: set[int] = set()
    for row_number, values in enumerate(frame.itertuples(index=False, name=None), start=1):
        if edits and row_number in edits:
            values = list(values)
            for column, replacement in edits[row_number].items():
                values[frame.columns.get_loc(column)] = replacement
        currency = None
        for field in TARGET_FIELDS:
            source = mapped.get(field)
            if source is None:
                output[field].append(None)
                continue
            source_position = source_positions.get(source)
            raw = values[source_position] if source_position is not None else None
            companion = ""
            field_cache = clean_cache.get(field)
            if field_cache is None:
                cleaned, reason, explanation = _clean_value(field, raw)
                unit = None
            else:
                raw_text = raw if isinstance(raw, str) else None if pd.isna(raw) else str(raw)
                if field == "price" and currency_pos is not None:
                    companion = str(values[currency_pos]).strip()
                cache_key = (raw_text, companion) if companion else raw_text
                cached = field_cache.get(cache_key)
                if cached is not None:
                    cleaned, reason, explanation, unit = cached
                else:
                    if field == "price":
                        cleaned, reason, explanation, unit = _clean_price(raw_text, header_units, companion)
                    else:
                        cleaned, reason, explanation = _clean_value(field, raw)
                        unit = None
                    if len(field_cache) < 2048:
                        field_cache[cache_key] = (cleaned, reason, explanation, unit)
            if (
                reason is None
                and cleaned is None
                and field in {"price", "stock", "date"}
                and (raw is None or pd.isna(raw) or not str(raw).strip())
            ):
                reason = "INVALID_DATE" if field == "date" else "INVALID_NUMERIC"
                explanation = f"Mapped {field} value is missing."
            if field == "name" and cleaned is None:
                reason, explanation = "MISSING_REQUIRED_VALUE", "Product name is required."
            elif field in {"price", "stock"} and cleaned is not None and cleaned < 0:
                cleaned, reason, explanation = None, "VALIDATION_FAILED", f"{field.title()} cannot be negative."
            if reason:
                stage = "validation" if reason in {"VALIDATION_FAILED", "MISSING_REQUIRED_VALUE"} else "cleaning"
                message = explanation or "Invalid value."
                if field == "price" and currency_source and currency_pos is not None and companion:
                    currency_message = "Associated price rejected. " + message
                    quarantine.append(_quarantine(
                        row_number, currency_source, values[currency_pos], "currency", reason, currency_message, stage
                    ))
                    issues.append({"row_number": row_number, "field": "currency", "message": currency_message})
                quarantine.append(_quarantine(row_number, source, raw, field, reason, message, stage))
                issues.append({"row_number": row_number, "field": field, "message": message})
                invalid_row_numbers.add(row_number)
            if field == "price" and cleaned is not None:
                currency = unit
                observed_units.add(currency)
            output[field].append(cleaned)
        output["currency"].append(currency)

    warnings = []
    if "price" in mapped and not currency_source and any(
        {"currency", "ccy"} & set(normalize_header(str(c)).split()) for c in frame.columns
    ):
        warnings.append("EXCLUDED_CURRENCY_COLUMN")
    if observed_units.intersection(_COMPATIBLE):
        warnings.append("AMBIGUOUS_CURRENCY")
    if len(observed_units - {None}) > 1:
        warnings.append("MIXED_CURRENCY")
    if None in observed_units and len(observed_units) > 1:
        warnings.append("MISSING_CURRENCY")
    # Never let pandas infer float64 for columns containing integers and nulls.
    cleaned = pd.DataFrame(output, dtype=object)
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
            "currency_warnings": warnings,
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


def write_csv(output: TextIO, columns: Iterable[str], rows: Iterable[Iterable[object]]) -> None:
    """Serialize exact values without a second, type-inferred DataFrame."""
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(map(safe_export_value, columns))
    for row in rows:
        writer.writerow(map(export_value, row))


def export_value(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, int):
        return str(value)
    return safe_export_value(value)
