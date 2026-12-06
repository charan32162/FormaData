import csv
import io
import re

import pandas as pd

from app.schemas import ColumnProfile, DatasetProfile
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
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","
    try:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
        raw_headers = next(reader)
    except (csv.Error, StopIteration) as exc:
        raise CsvInputError("We couldn't parse this CSV header. Check the delimiter and quoting.") from exc
    headers = _unique_headers(raw_headers)
    if len(headers) > max_columns:
        raise CsvInputError(f"This CSV has {len(headers)} columns; the limit is {max_columns}.")
    row_count = 0
    try:
        for row_number, row in enumerate(reader, start=2):
            if not row:
                continue
            row_count += 1
            if len(row) != len(headers):
                raise CsvInputError(
                    f"CSV row {row_number} has {len(row)} values; expected {len(headers)}."
                )
            if row_count > max_rows:
                raise CsvInputError(f"This CSV has more than {max_rows:,} rows; the limit is {max_rows:,}.")
    except csv.Error as exc:
        raise CsvInputError("We couldn't parse this CSV. Check the delimiter, header row, and quoting.") from exc
    try:
        frame = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            header=0,
            names=headers,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            on_bad_lines="error",
            nrows=max_rows + 1,
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError, ValueError) as exc:
        raise CsvInputError("We couldn't parse this CSV. Check the delimiter, header row, and quoting.") from exc
    if frame.empty and len(frame.columns) == 0:
        raise CsvInputError("The CSV must include a header row and at least one data row.")
    if frame.empty:
        raise CsvInputError("The CSV header is present, but there are no data rows to process.")
    if len(frame.columns) > max_columns:
        raise CsvInputError(f"This CSV has {len(frame.columns)} columns; the limit is {max_columns}.")
    if len(frame) > max_rows:
        raise CsvInputError(f"This CSV has more than {max_rows:,} rows; the limit is {max_rows:,}.")
    upload_id = store.add_dataset(frame, filename)
    return build_profile(upload_id, frame, filename)


def _infer_type(series: pd.Series) -> str:
    values = series.dropna().astype(str).str.strip()
    values = values[values.ne("")]
    if values.empty:
        return "empty"
    numeric = pd.to_numeric(values.str.replace(r"[,$€£₹\s]", "", regex=True), errors="coerce")
    if numeric.notna().mean() >= 0.8:
        return "number"
    dates = pd.to_datetime(values, errors="coerce", format="mixed")
    if dates.notna().mean() >= 0.8:
        return "date"
    return "text"


def _safe_value(value: object) -> str | None:
    if pd.isna(value):
        return None
    return str(value)[:500]


def build_profile(upload_id: str, frame: pd.DataFrame, filename: str) -> DatasetProfile:
    columns = [
        ColumnProfile(
            name=str(name),
            inferred_type=_infer_type(frame[name]),
            missing_count=int(frame[name].isna().sum() + frame[name].astype(str).str.strip().eq("").sum()),
            sample_values=[
                str(value).strip()[:120]
                for value in frame[name].dropna().astype(str)
                if str(value).strip()
            ][:3],
        )
        for name in frame.columns
    ]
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


def safe_export_value(value: object) -> object:
    if not isinstance(value, str):
        return value
    if re.match(r"^[\s\x00-\x1f\u200b\uFEFF]*[=+\-@]", value):
        return "'" + value
    return value
