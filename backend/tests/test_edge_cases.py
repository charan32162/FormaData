import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.csv_service import CsvInputError, parse_csv, safe_export_value
from app.services.transform import parse_date, parse_price, parse_stock, process_frame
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
        ("₹ 1,250", 1250.0),
        ("-1", None),
        ("Infinity", None),
        ("1e9999", None),
        ("not-a-number", None),
    ],
)
def test_price_edge_cases(value, expected):
    assert parse_price(value) == expected


@pytest.mark.parametrize(("value", "expected"), [("2,000", 2000), ("2.5", None), ("-1", None), ("Infinity", None)])
def test_stock_edge_cases(value, expected):
    assert parse_stock(value) == expected


def test_invalid_dates_and_excel_leap_day():
    assert parse_date("2024-02-29") == "2024-02-29"
    assert parse_date("2023-02-29") is None
    assert parse_date("not a date") is None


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
                {"target_field": "product_name", "source_column": "Product"},
                {"target_field": "price", "source_column": "Price"},
            ],
        },
    )
    assert processed.status_code == 200
    body = processed.json()
    assert (body["total_rows"], body["valid_rows"], body["invalid_rows"]) == (2, 1, 1)
    assert body["cleaned_preview"][1]["product_name"] is None
    exported = client.get(f"/api/exports/{body['process_id']}/cleaned.csv")
    assert len(exported.text.strip().splitlines()) == 3
    report = client.get(f"/api/exports/{body['process_id']}/validation.json").json()
    assert report["summary"]["total_rows"] == 2
    assert report["issues"][0]["row_number"] == 2


def test_formula_export_neutralizes_whitespace_and_control_prefixes():
    assert safe_export_value("  =1+1") == "'  =1+1"
    assert safe_export_value("\t@SUM(A1)") == "'\t@SUM(A1)"
    assert safe_export_value("\uFEFF+cmd") == "'\uFEFF+cmd"


def test_cleaning_keeps_original_row_count_for_missing_and_extra_mapping():
    frame = pd.DataFrame([{"Product": " Chair "}, {"Product": "Table"}])
    result = process_frame(
        frame,
        [ApprovedMapping(target_field="product_name", source_column="Product")],
    )
    assert len(result.cleaned) == len(frame)
    assert result.cleaned["product_name"].tolist() == ["Chair", "Table"]
    assert result.report["invalid_rows"] == 0
