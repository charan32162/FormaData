import csv
import io
import re
from itertools import islice
from uuid import uuid4

import pandas as pd

from app.schemas import ColumnProfile, DatasetProfile
from app.services.dates import AmbiguousDateError, parse_date
from app.store import store


class CsvInputError(ValueError):
    pass


def sanitize_filename(filename: str) -> str:
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    sanitized = "".join(character for character in basename if character.isprintable()).strip()
    if not sanitized or len(sanitized) > 255:
        raise CsvInputError("Filename must be between 1 and 255 printable characters.")
    return sanitized


def _decode(contents: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return contents.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise CsvInputError("This file encoding is not supported. Save the file as UTF-8 CSV and try again.")


def _unique_headers(headers: list[str]) -> list[str]:
    used: set[str] = set()
    result: list[str] = []
    for index, value in enumerate(headers):
        name = (value or "").strip() or f"column_{index + 1}"
        candidate = name
        suffix = 2
        while candidate in used:
            candidate = f"{name}_{suffix}"
            suffix += 1
        used.add(candidate)
        result.append(candidate)
    return result


def parse_csv(contents: bytes, filename: str, max_rows: int, max_columns: int) -> DatasetProfile:
    if not contents or not contents.strip():
        raise CsvInputError("The uploaded CSV is empty.")
    text = _decode(contents)
    if "\x00" in text:
        raise CsvInputError("This file doesn't look like a text CSV. Save it as a UTF-8 CSV and try again.")
    stream = io.StringIO(text, newline="")
    # A malformed body can defeat Sniffer. Never flatten a delimited header
    # into one column just because a later row has the wrong width.
    candidates = []
    for separator in ",;\t|":
        stream.seek(0)
        try:
            if len(next(csv.reader(stream, delimiter=separator, strict=True), [])) > 1:
                candidates.append(separator)
        except csv.Error:
            continue
    delimiter = candidates[0] if candidates else ","
    if len(candidates) > 1:
        try:
            delimiter = csv.Sniffer().sniff(text[:8192], delimiters="".join(candidates)).delimiter
        except csv.Error as exc:
            raise CsvInputError("Ambiguous CSV delimiter. Quote fields containing separators.") from exc
    stream.seek(0)
    try:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        raw_headers = next(reader)
    except (csv.Error, StopIteration) as exc:
        raise CsvInputError("We couldn't parse this CSV header. Check the delimiter and quoting.") from exc
    if not raw_headers:
        raise CsvInputError("A header row is required.")
    if len(raw_headers) > max_columns:
        raise CsvInputError(f"This CSV has {len(raw_headers)} columns; the limit is {max_columns}.")
    try:
        return register_table(filename, raw_headers, reader, max_rows, max_columns)
    except csv.Error as exc:
        raise CsvInputError("We couldn't parse this CSV. Check the delimiter, header row, and quoting.") from exc


def register_table(filename, raw_headers, reader, max_rows, max_columns):
    if not raw_headers or len(raw_headers) > max_columns:
        raise CsvInputError("Invalid column count.")
    headers = _unique_headers(raw_headers)
    if any(len(h) > 255 for h in headers):
        raise CsvInputError("Column names must fit within 255 characters after disambiguation.")
    # A single reader avoids conflicting blank-record policies between csv and pandas.
    columns: list[list[str]] = [[] for _ in headers]
    skipped = 0
    for row_number, row in enumerate(reader, start=2):
        if not row:
            skipped += 1
            continue
        if len(row) != len(headers):
            raise CsvInputError(f"CSV row {row_number} has {len(row)} values; expected {len(headers)}.")
        if len(columns[0]) >= max_rows:
            raise CsvInputError(f"This CSV has more than {max_rows:,} rows; the limit is {max_rows:,}.")
        if len(columns[0])*len(headers) + len(row) > 600_000:
            raise CsvInputError("Input exceeds 600,000 cells.")
        for column, value in zip(columns, row):
            if len(value) > 32767:
                raise CsvInputError("A cell exceeds 32,767 characters.")
            column.append(value)
    if not columns[0]:
        raise CsvInputError("The CSV header is present, but there are no data rows to process.")
    frame = pd.DataFrame(dict(zip(headers, columns)), dtype=object)
    del columns
    profile = build_profile(str(uuid4()), frame, filename)
    # Include every affected source, including the first occurrence and suffix collisions.
    originals = [v.strip() or f"column_{i}" for i, v in enumerate(raw_headers, 1)]
    profile.duplicate_headers = [
        name for name, original in zip(headers, originals)
        if originals.count(original) > 1 or name != original
    ]
    profile.skipped_blank_records = skipped
    store.add_dataset(frame, profile)
    return profile


def _infer_type(values: list[str], name: str) -> str:
    if not values:
        return "empty"
    if re.search(r"(?:^|[^a-z0-9])(?:sku|barcode|id|code)(?:$|[^a-z0-9])", name.lower()):
        return "text"
    # Type hints use bounded examples only. Cleaning still checks every mapped cell.
    numeric = dates = 0
    for value in values:
        if re.fullmatch(r"[$€£₹]?\s*[+-]?\d[\d.,\s]*", value):
            numeric += 1
        elif any(c.isdigit() for c in value):
            try:
                dates += int(parse_date(value) is not None)
            except AmbiguousDateError:
                pass
    if numeric >= 0.8 * len(values):
        return "number"
    return "date" if dates >= 0.8 * len(values) else "text"


def _column_profile(name: str, series: pd.Series) -> ColumnProfile:
    # Intake always supplies strings, including empty fields.
    sample = list(islice((v for v in map(str.strip, series) if v), 256))
    return ColumnProfile(
        name=name,
        inferred_type=_infer_type(sample, name),
        missing_count=sum(not v.strip() for v in series),
        sample_values=[v[:120] for v in sample[:3]],
    )


def _safe_value(value: object) -> str | None:
    if pd.isna(value):
        return None
    return str(value)[:500]


def build_profile(upload_id: str, frame: pd.DataFrame, filename: str) -> DatasetProfile:
    columns = [_column_profile(name, frame[name]) for name in frame.columns]
    preview = [
        {str(key): _safe_value(value) for key, value in row.items()}
        for row in frame.head(8).to_dict(orient="records")
    ]
    return DatasetProfile(
        upload_id=upload_id,
        filename=filename,
        row_count=len(frame),
        column_count=len(frame.columns),
        duplicate_rows=int(frame.duplicated().sum()),
        columns=columns,
        preview=preview,
    )


_FORMULA_PREFIX = re.compile(r"^[\s\x00-\x1f\u200b\uFEFF]*[=+\-@]")


def safe_export_value(value: object) -> object:
    if not isinstance(value, str):
        return value
    if _FORMULA_PREFIX.match(value):
        return "'" + value
    return value
