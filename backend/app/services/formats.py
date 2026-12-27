"""Bounded adapters. Only the explicit upload call registers a dataset."""
import io
import json
import re
from datetime import date
from decimal import Decimal
from itertools import islice
from threading import BoundedSemaphore
from time import monotonic
from zipfile import ZipFile

from defusedxml.ElementTree import iterparse
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import column_index_from_string, get_column_letter

from app.services.csv_service import CsvInputError, parse_csv, register_table

MAX_CELLS = 600_000
MAX_TEXT = 32767
slots = BoundedSemaphore(2)


def check(condition, message):
    if not condition:
        raise CsvInputError(message)


def text(value):
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        value = Decimal(str(value))
    if isinstance(value, Decimal):
        check(value.is_finite() and abs(value.adjusted()) <= 1000, "Unsupported numeric range.")
        value = format(value, "f")
    value = str(value)
    check(len(value) <= MAX_TEXT and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value),
          "A cell exceeds 32,767 characters or contains unsupported control characters.")
    return value


def unique(pairs, budget):
    obj = {}
    for name, value in pairs:
        check(name and name == name.strip() and len(text(name)) <= 255, "Use nonblank, trimmed JSON keys.")
        check(name not in obj, "Duplicate JSON key.")
        check(not isinstance(value, (list, dict)), "Nested JSON fields are unsupported.")
        obj[name] = text(value)
        budget[0] -= len(name)+len(obj[name])
        check(budget[0] >= 0, "Expanded JSON text exceeds the limit.")
    return obj


def parse_json(data, rows, columns, deadline):
    raw = data.decode("utf-8-sig")
    # Bound nesting before materializing Python objects.
    depth = entries = 0
    for token in re.finditer(r'"(?:[^"\\]|\\.)*"|[\[\]{},]', raw):
        if token[0] == ",":
            entries += 1
            check(entries < MAX_CELLS, "Too many JSON entries.")
        elif token[0][0] != '"':
            depth += 1 if token[0] in "[{" else -1
            check(0 <= depth <= 2, "Use a flat JSON array of objects without nested fields.")
    budget = [16*1024**2]
    records = json.loads(raw, object_pairs_hook=lambda pairs: unique(pairs, budget), parse_int=Decimal,
                         parse_float=Decimal, parse_constant=Decimal)
    check(isinstance(records, list) and 0 < len(records) <= rows, "Expected a nonempty JSON array within the row limit.")
    keys = {}
    for record in records:
        check(isinstance(record, dict), "Each record must be a flat object.")
        keys.update(dict.fromkeys(record))
        check(len(keys) <= columns and len(keys)*len(records) <= MAX_CELLS, "JSON exceeds column or cell limit.")
        check(monotonic() < deadline, "JSON parsing timed out.")
    check(keys, "No JSON columns found.")
    return list(keys), ([record.get(k, "") for k in keys] for record in records)


def preflight(data, rows, columns, deadline):
    merged = False
    with ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        check(len(names) <= 512 and len(set(names)) == len(names) and
              sum(f.file_size for f in archive.infolist()) <= 48*1024**2, "Workbook exceeds archive limits.")
        check("xl/workbook.xml" in names and not any("vbaproject" in n.lower() for n in names)
              and b"macroEnabled" not in archive.read("[Content_Types].xml"), "Use a macro-free XLSX workbook.")
        sheets = [n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml")]
        check(0 < len(sheets) <= 12, "Choose a workbook with up to 12 worksheets.")
        for name in sheets:
            height = width = count = previous_row = last_column = row_number = 0
            numeric = None
            with archive.open(name) as stream:
                for _, node in iterparse(stream):
                    kind = node.tag.rsplit("}", 1)[-1]
                    if kind == "v":
                        numeric = node.text
                    if kind == "c":
                        if numeric and node.get("t","n")=="n" and any(c in numeric for c in ".Ee"):
                            check(Decimal(numeric) == Decimal(str(float(numeric))) and Decimal(numeric).is_finite(),
                                  "Excel numeric precision exceeds reader limits. Store it as text.")
                        numeric = None
                        count += 1
                        ref = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", node.get("r", ""))
                        check(ref, "Unsupported cell coordinates.")
                        column = column_index_from_string(ref[1])
                        check(column > last_column and (not row_number or int(ref[2]) == row_number),
                              "Duplicate or unordered Excel cell.")
                        last_column = column
                        row_number = int(ref[2])
                        width = max(width, column)
                        height = max(height, int(ref[2]))
                        check(height <= rows+100 and width <= columns and height*width <= MAX_CELLS+columns
                              and count <= MAX_CELLS+columns, "Worksheet exceeds row, column or cell limits.")
                    elif kind == "row":
                        position = int(node.get("r",previous_row+1))
                        check(previous_row < position <= rows+100 and row_number in (0,position),
                              "Invalid or unordered Excel row.")
                        previous_row, last_column, row_number = position, 0, 0
                    elif kind == "mergeCell":
                        merged = True
                    elif kind == "f":
                        raise CsvInputError("Formula cells are unsupported. Supply verified values only.")
                    node.clear()
                    check(monotonic() < deadline, "Workbook parsing timed out.")
    return merged


def workbook(data, rows, columns, deadline, sheet, header, inspect):
    merged = preflight(data, rows, columns, deadline)
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        names = [ws.title for ws in book.worksheets]
        check(names and len(names) <= 12, "No supported worksheets.")
        check(inspect or sheet in names, "Select a worksheet explicitly.")
        selected = names[0] if sheet is None else sheet
        check(selected in names and 1 <= header <= 100, "Invalid sheet or header row.")
        ws = book[selected]
        ws.reset_dimensions()
        records = []
        characters = 0
        width = 0
        for row in islice(ws.iter_rows(min_row=header), 9 if inspect else rows+2):
            check(monotonic() < deadline, "Workbook parsing timed out.")
            fields = []
            for cell in row:
                check(cell.data_type not in ("f","e"), "Replace formulas and Excel errors with verified values.")
                fields.append(text(cell.value))
                characters += len(fields[-1])
                check(characters <= 16*1024**2, "Expanded cell text exceeds the limit.")
            width = max(width, len(fields))
            records.append(fields)
            check(width <= columns and len(records) <= rows+1 and len(records)*width <= MAX_CELLS+columns,
                  "Worksheet exceeds row, column or cell limit.")
        if inspect:
            return dict(sheets=names, selected=selected, merged=merged,
                        preview=[[v[:120] for v in r[:10]] for r in records])
        check(len(records)>1 and any(records[0]), "Empty worksheet or missing header. Select another sheet or row.")
        check(any(any(row) for row in records[1:]), "The worksheet contains no data.")
        return records[0]+[""]*(width-len(records[0])), (r+[""]*(width-len(r)) for r in records[1:])
    finally:
        book.close()


def ingest(data, filename, rows, columns, sheet=None, header=1, inspect=False):
    ext = filename.lower().rsplit(".", 1)[-1]
    with slots:
        deadline = monotonic()+90
        try:
            if ext == "csv" and not inspect:
                check(not data.startswith(b"PK\x03\x04"), "Expected CSV text.")
                if data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"[",b"{")):
                    try:
                        json.loads(data)
                    except (ValueError, UnicodeError, RecursionError):
                        pass
                    else:
                        raise CsvInputError("This appears to be JSON. Use a .json filename.")
                return parse_csv(data, filename, rows, columns)
            if ext == "xlsx":
                table = workbook(data, rows, columns, deadline, sheet, header, inspect)
                if inspect:
                    return table
            elif ext == "json" and not inspect:
                table = parse_json(data, rows, columns, deadline)
            else:
                raise CsvInputError("Use CSV, XLSX or a JSON array.")
            return register_table(filename, *table, rows, columns)
        except CsvInputError:
            raise
        except Exception as exc:
            raise CsvInputError("Invalid file. Check the workbook structure or UTF-8 JSON syntax.") from exc


def excel(frame):
    book = Workbook(write_only=True)
    ws = book.create_sheet("Inventory")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(frame.columns))}{len(frame)+1}"
    def cell(value, heading=False):
        raw = text(value)
        item = WriteOnlyCell(ws, raw)
        item.data_type = "s"
        if heading:
            item.font = Font(bold=True, color="FFFFFF")
            item.fill = PatternFill("solid", fgColor="173166")
        return item
    for i, name in enumerate(frame.columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = 38 if name == "name" else 21
    ws.append([cell(name, True) for name in frame.columns])
    for row in frame.itertuples(index=False, name=None):
        ws.append([cell(v) for v in row])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
