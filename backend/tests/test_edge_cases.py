import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.csv_service import CsvInputError, parse_csv, safe_export_value
from app.services.transform import AmbiguousDateError, NumericValueError, parse_date, parse_price, parse_stock, process_frame
from app.schemas import ApprovedMapping

client = TestClient(app)


def test_utf8_bom_and_semicolon_delimiter():
    profile = parse_csv(
        "\ufeffProduct;Price\nCafé;€1,200.50\n".encode("utf-8"),
        "inventory.csv",
        max_rows=100,
        max_columns=10,
    )
    assert profile.row_count == 1
    assert [column.name for column in profile.columns] == ["Product", "Price"]
    assert profile.preview[0]["Product"] == "Café"


def test_tab_delimiter_and_latin1_encoding():
    profile = parse_csv(
        "Product\tPrice\nCrème brûlée\t9.50\n".encode("latin-1"),
        "tab-separated.csv",
        max_rows=10,
        max_columns=10,
    )
    assert [column.name for column in profile.columns] == ["Product", "Price"]
    assert profile.preview[0]["Product"] == "Crème brûlée"


def test_cp1252_encoding_and_embedded_newline():
    profile = parse_csv(
        b"Product,Notes\r\nCaf\xe9,\"first line\nsecond line\"\r\n",
        "legacy.csv",
        max_rows=100,
        max_columns=10,
    )
    assert profile.row_count == 1
    assert profile.preview[0]["Product"] == "Café"
    assert profile.preview[0]["Notes"] == "first line\nsecond line"


def test_header_only_empty_and_unterminated_quote_csvs_are_rejected():
    for data in (b"Product,Price\n", b"Product,Price\n\n", b'Product,Price\nMug,"10\n'):
        with pytest.raises(CsvInputError):
            parse_csv(data, "empty-or-malformed.csv", max_rows=10, max_columns=10)


def test_csv_row_and_column_limits_are_enforced_before_dataframe_creation():
    with pytest.raises(CsvInputError, match="columns"):
        parse_csv(b"A,B,C\n1,2,3\n", "wide.csv", max_rows=10, max_columns=2)
    with pytest.raises(CsvInputError, match="rows"):
        parse_csv(b"A\n1\n2\n", "long.csv", max_rows=1, max_columns=2)


def test_upload_byte_limit_is_bounded(monkeypatch):
    monkeypatch.setattr("app.main.settings.max_upload_bytes", 10)
    response = client.post(
        "/api/uploads",
        files={"file": ("large.csv", b"Product\n" + b"x" * 10, "text/csv")},
    )
    assert response.status_code == 413


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("$1,200.50", 1200.5),
        ("-1", -1),
    ],
)
def test_price_edge_cases(value, expected):
    assert parse_price(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1,234.50", 1234.50),
        ("1.234,50", 1234.50),
        ("$1,200.50", 1200.50),
        ("€1.234,50", 1234.50),
        ("1200", 1200),
        ("1200.50", 1200.50),
        ("-1,25", -1.25),
        ("-$1,200.50", -1200.50),
        ("€-1.234,50", -1234.50),
        ("(€ 1.234,50)", -1234.50),
    ],
)
def test_locale_numeric_formats(value, expected):
    assert parse_price(value) == expected


@pytest.mark.parametrize("value", ["1,234", "1.234", "12,34,567", "12..50", "1,23,45"])
def test_ambiguous_and_malformed_numeric_formats_are_rejected(value):
    with pytest.raises(NumericValueError):
        parse_price(value)


def test_numeric_empty_and_missing_values():
    assert parse_price("") is None
    assert parse_price(None) is None


def test_long_unicode_text_value_survives_deterministic_cleaning():
    value = f"  {'x' * 10_000} 🌱 "
    result = process_frame(
        pd.DataFrame([{"Product": value}]),
        [ApprovedMapping(approved=True, target_field="name", source_column="Product")],
    )
    assert result.cleaned.iloc[0]["name"] == f"{'x' * 10_000} 🌱"


@pytest.mark.parametrize(("value", "expected"), [("2000", 2000), ("-1", -1)])
def test_stock_edge_cases(value, expected):
    assert parse_stock(value) == expected


@pytest.mark.parametrize("value", ["Infinity", "1e9999", "not-a-number"])
def test_invalid_numeric_values_raise_for_quarantine(value):
    with pytest.raises(NumericValueError):
        parse_price(value)


def test_invalid_dates_and_excel_leap_day():
    assert parse_date("2024-02-29") == "2024-02-29"
    assert parse_date("2023-02-29") is None
    assert parse_date("not a date") is None
    with pytest.raises(AmbiguousDateError):
        parse_date("03/04/2024")
    assert parse_date("13/04/2024") == "2024-04-13"


def test_invalid_rows_are_retained_in_cleaned_export_and_report():
    upload = client.post(
        "/api/uploads",
        files={
            "file": (
                "rows.csv",
                b"Product,Price\nDesk Lamp,$5\n,Infinity\n",
                "text/csv",
            )
        },
    ).json()
    processed = client.post(
        "/api/process",
        json={
            "upload_id": upload["upload_id"],
            "mappings": [
                {"target_field": "name", "source_column": "Product", "approved": True},
                {"target_field": "price", "source_column": "Price", "approved": True},
            ],
        },
    )
    assert processed.status_code == 200
    body = processed.json()
    assert (body["total_rows"], body["valid_rows"], body["invalid_rows"]) == (2, 1, 1)
    assert body["cleaned_preview"][1]["name"] is None
    exported = client.get(f"/api/exports/{body['process_id']}/cleaned.csv")
    assert len(exported.text.strip().splitlines()) == 3
    report = client.get(f"/api/exports/{body['process_id']}/validation.json").json()
    assert report["summary"]["total_rows"] == 2
    assert report["issues"][0]["row_number"] == 2
    price_quarantine = next(entry for entry in report["quarantine"] if entry["source_column"] == "Price")
    assert price_quarantine["raw_value"] == "Infinity"
    quarantine = client.get(f"/api/exports/{body['process_id']}/quarantine.json")
    assert quarantine.status_code == 200
    assert next(item for item in quarantine.json() if item["source_column"] == "Price")["reason_code"] == "UNSUPPORTED_FORMAT"


def test_quarantine_csv_preserves_original_value_without_formula_execution():
    upload = client.post(
        "/api/uploads",
        files={"file": ("formula.csv", b"Product,Price\nDesk Lamp,=2+2\n", "text/csv")},
    ).json()
    processed = client.post(
        "/api/process",
        json={
            "upload_id": upload["upload_id"],
            "mappings": [
                {"target_field": "name", "source_column": "Product", "approved": True},
                {"target_field": "price", "source_column": "Price", "approved": True},
            ],
        },
    )
    process_id = processed.json()["process_id"]
    quarantine = client.get(f"/api/exports/{process_id}/quarantine.csv")
    assert quarantine.status_code == 200
    assert "'=2+2" in quarantine.text
    report = client.get(f"/api/exports/{process_id}/validation.json").json()
    assert report["quarantine"][0]["raw_value"] == "=2+2"


def test_empty_quarantine_csv_has_a_header():
    upload = client.post(
        "/api/uploads",
        files={"file": ("clean.csv", b"Product\nDesk Lamp\n", "text/csv")},
    ).json()
    processed = client.post(
        "/api/process",
        json={"upload_id": upload["upload_id"], "mappings": [{"target_field": "name", "source_column": "Product", "approved": True}]},
    )
    quarantine = client.get(
        f"/api/exports/{processed.json()['process_id']}/quarantine.csv"
    )
    assert quarantine.status_code == 200
    assert quarantine.text.startswith("row_number,source_column,raw_value")


def test_formula_export_neutralizes_whitespace_and_control_prefixes():
    assert safe_export_value("  =1+1") == "'  =1+1"
    assert safe_export_value("\t@SUM(A1)") == "'\t@SUM(A1)"
    assert safe_export_value("\uFEFF+cmd") == "'\uFEFF+cmd"


def test_cleaning_keeps_original_row_count_for_missing_and_extra_mapping():
    frame = pd.DataFrame([{"Product": " Chair "}, {"Product": "Table"}])
    result = process_frame(
        frame,
        [ApprovedMapping(approved=True, target_field="name", source_column="Product")],
    )
    assert len(result.cleaned) == len(frame)
    assert result.cleaned["name"].tolist() == ["Chair", "Table"]
    assert result.report["invalid_rows"] == 0


def test_duplicate_product_rows_are_not_silently_removed():
    frame = pd.DataFrame([{"Product": "Chair"}, {"Product": "Chair"}])
    result = process_frame(
        frame,
        [ApprovedMapping(approved=True, target_field="name", source_column="Product")],
    )
    assert len(result.cleaned) == 2
    assert result.report["total_rows"] == result.report["exported_rows"] == 2
    assert result.cleaned["name"].tolist() == ["Chair", "Chair"]


def test_process_100000_rows_within_configured_limit():
    frame = pd.DataFrame(
        {
            "Product": [f"Item {index}" for index in range(100_000)],
            "Price": ["12.50"] * 100_000,
        }
    )
    result = process_frame(
        frame,
        [
            ApprovedMapping(approved=True, target_field="name", source_column="Product"),
            ApprovedMapping(approved=True, target_field="price", source_column="Price"),
        ],
    )
    assert len(result.cleaned) == 100_000
    assert result.report["valid_rows"] == 100_000
    assert result.cleaned.iloc[-1]["name"] == "Item 99999"
