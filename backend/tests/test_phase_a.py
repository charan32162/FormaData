"""Phase A regression cases, including independent review findings."""
import csv
import io
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import csv_service
from app.store import store

client = TestClient(app)


def upload(data):
    r = client.post("/api/uploads", files={"file": ("local.csv", data.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    return r.json()


def suggest(profile):
    r = client.post("/api/mappings/suggest", json={"upload_id": profile["upload_id"]})
    assert r.status_code == 200
    return {m["target_field"]: m for m in r.json()["mappings"]}


def process(data, **fields):
    profile = upload(data)
    fields["name"] = "Product"
    r = client.post("/api/process", json={
        "upload_id": profile["upload_id"],
        "mappings": [{"target_field": k, "source_column": v, "approved": True} for k, v in fields.items()],
    })
    assert r.status_code == 200, r.text
    return r.json()


def download(result, name):
    response = client.get(f"/api/exports/{result['process_id']}/{name}")
    assert response.status_code == 200
    if name.endswith(".csv"):
        return list(csv.DictReader(io.StringIO(response.text, newline="")))
    return response.json()


def test_competing_headers_and_specific_identifiers():
    m = suggest(upload("Product Code,Name,Unit Price,List Price,Invoice Number\nA10,Desk,45,60,842\n"))
    assert m["name"]["source_column"] == "Name"
    assert m["sku"]["source_column"] == "Product Code"
    assert m["date"]["source_column"] is None
    assert m["price"]["status"] == "needs_review"
    assert m["price"]["source_column"] is None
    assert m["price"]["confidence"] == 0


@pytest.mark.parametrize("header", ["Product Code", "Item No.", "Product ID", "Product SKU", "ProductCode"])
def test_code_alone_is_never_a_name(header):
    m = suggest(upload(f"{header}\nA10\n"))
    assert m["name"]["source_column"] is None
    assert m["sku"]["source_column"] == header


def test_substrings_and_competing_name_sources():
    m = suggest(upload("Name,Title,Candidate,Costume,Stocking\nDesk,Lamp,x,y,z\n"))
    assert m["name"]["status"] == "needs_review"
    assert all(v["source_column"] is None for v in m.values())


@pytest.mark.parametrize("raw", ["today", "now", "12:30", "2024", "2024-02", "Feb 2", "03/04/2024T12:00:00", "2024-02-30"])
def test_incomplete_or_ambiguous_dates(raw):
    result = process(f"Product,Date\nA,{raw}\n", date="Date")
    assert result["quarantined_rows"] == 1
    assert result["quarantine"][0]["raw_value"] == raw
    assert result["cleaned_preview"][0]["date"] is None


@pytest.mark.parametrize("raw", ["2024-03-14", "2024/3/14", "03/14/2024", "14.03.2024", "2024-03-14T23:00:00Z", "14 March 2024"])
def test_absolute_dates(raw):
    data = f"Product,Date\nA,{raw}\n"
    first = process(data, date="Date")["cleaned_preview"]
    assert first == process(data, date="Date")["cleaned_preview"]
    assert first[0]["date"] == "2024-03-14"


def test_exact_large_values_and_all_downloads():
    result = process("Product,Price,Stock\nA,9007199254740993.25,9007199254740993\n"
                     "B,0.0001,\nC,12,9223372036854775807\nD,4,-1\nE,3,9223372036854775808\n"
                     "F,2,$4\nG,1,2.5\nH,=2+2,1\n", stock="Stock", price="Price")
    rows = download(result, "cleaned.csv")
    assert rows[0]["stock"] == "9007199254740993"
    assert rows[2]["stock"] == "9223372036854775807"
    assert rows[0]["price"] == "9007199254740993.25"
    assert rows[1]["price"] == "0.0001"
    assert rows == [{k: v if v is not None else "" for k, v in row.items()} for row in result["cleaned_preview"]]
    q = download(result, "quarantine.json")
    assert [e["raw_value"] for e in q] == ["", "-1", "9223372036854775808", "$4", "2.5", "=2+2"]
    assert download(result, "quarantine.csv")[-1]["raw_value"] == "'=2+2"
    report = download(result, "validation.json")
    assert report["quarantine"] == q
    assert report["summary"]["exported_rows"] == len(rows) == result["accepted_rows"] + result["quarantined_rows"] == 8


def test_preserve_money_and_flag_currency_risks():
    result = process("Product,Price\nA,$5\nB,€5\nC,₹5\nD,USD 5\nE,5\nF,£5\n", price="Price")
    rows = download(result, "cleaned.csv")
    assert [r["currency"] for r in rows] == ["$", "EUR", "INR", "USD", "", "£"]
    assert all(r["price"] == "5" for r in rows)
    assert set(result["currency_warnings"]) == {"AMBIGUOUS_CURRENCY", "MIXED_CURRENCY", "MISSING_CURRENCY"}
    assert download(result, "validation.json")["summary"]["currency_warnings"] == result["currency_warnings"]


def test_header_currency_and_conflicting_units():
    result = process("Product,Price USD\nA,12\nB,$9\nC,€9\n", price="Price USD")
    assert [r["currency"] for r in result["cleaned_preview"]] == ["USD", "USD", None]
    assert result["quarantine"][0]["raw_value"] == "€9"
    assert result["quarantine"][0]["reason_code"] == "CURRENCY_CONFLICT"


@pytest.mark.parametrize("extra", [{}, {"approved": False}, {"approved": 1}, {"approved": "true"}])
def test_every_applied_mapping_needs_boolean_approval(extra):
    p = upload("Product,Price\nA,12\n")
    payload = {"upload_id": p["upload_id"], "mappings": [
        {"target_field": "name", "source_column": "Product", "approved": True},
        {"target_field": "price", "source_column": "Price", **extra},
    ]}
    assert client.post("/api/process", json=payload).status_code == 422


@pytest.mark.parametrize("target,source", [("price", "Product"), ("name", "Price"), ("foo", "Price"),
                                           ("price", "unknown"), ("price", None), ("price", "")])
def test_invalid_and_duplicate_mappings(target, source):
    p = upload("Product,Price\nA,12\n")
    payload = {"upload_id": p["upload_id"], "mappings": [
        {"target_field": "name", "source_column": "Product", "approved": True},
        {"target_field": target, "source_column": source, "approved": True},
    ]}
    assert client.post("/api/process", json=payload).status_code == 422


def test_whitespace_record_is_a_recoverable_missing_name():
    result = process("Product\nChair\n  \n\nDesk\n")
    assert result["total_rows"] == 3
    assert result["quarantine"][0]["raw_value"] == "  "
    assert result["quarantine"][0]["row_number"] == 2


def test_profile_reused_until_expiry(monkeypatch):
    from app import main
    calls = []
    original = csv_service.build_profile

    def record(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(csv_service, "build_profile", record)
    monkeypatch.setattr(main, "build_profile", record, raising=False)
    p = upload("Product,SKU\nChair,000012\n")
    assert suggest(p) == suggest(p)
    assert len(calls) == 1
    assert p["columns"][1]["inferred_type"] == "text"
    store.get_dataset(p["upload_id"]).created_at -= timedelta(days=1)
    assert client.post("/api/mappings/suggest", json={"upload_id": p["upload_id"]}).status_code == 404


def test_extremely_long_number_and_empty_group_are_quarantined():
    result = process("Product,Stock\nA," + "9" * 5000 + "\nB,()\n", stock="Stock")
    assert result["quarantined_rows"] == 2
    assert len(result["quarantine"][0]["raw_value"]) == 5000


def test_review_and_all_row_evaluation(monkeypatch, tmp_path):
    import json
    from eval import run_eval

    result = run_eval.run_evaluation()
    assert result["rows"] == 20
    assert result["dataset_count"] == 9
    assert result["exact_dataset_mapping_accuracy"] == 1
    assert result["mapping_matches"] == result["mapping_fields"] == 45
    assert result["transformation_matches"] == result["transformation_fields"] == 120
    assert result["needs_review"] == 2 and result["unmapped"] == 1
    assert result["human_review_flags"] == 3 and result["quarantined_values"] == 10
    assert result["failures"] == 0

    source = run_eval.GOLDEN_DIR / "supplier_01.csv"
    (tmp_path / source.name).write_bytes(source.read_bytes())
    expected = source.with_suffix(".expected.json")
    labels = json.loads(expected.read_text(encoding="utf-8"))
    labels["rows"][1]["name"] = "deliberate miss"
    (tmp_path / expected.name).write_text(json.dumps(labels), encoding="utf-8")
    monkeypatch.setattr(run_eval, "GOLDEN_DIR", tmp_path)
    changed = run_eval.run_evaluation()
    assert changed["mapping_accuracy"] == 1
    assert changed["transformation_matches"] == 11
    assert changed["failed_cases"] == 1
    assert run_eval.main([]) == 1


def test_provider_requires_separate_consent(monkeypatch):
    from app import main
    from app.services.mapping import MockMappingProvider

    calls = []

    def fake_provider():
        calls.append(True)
        return MockMappingProvider()

    monkeypatch.setattr(main.settings, "ai_provider", "openai")
    monkeypatch.setattr(main, "get_provider", fake_provider)
    profile = upload("Product,Price\nDesk,12\n")
    assert profile["remote_available"]
    assert suggest(profile)["name"]["source_column"] == "Product"
    assert not calls
    response = client.post("/api/mappings/suggest", json={"upload_id": profile["upload_id"], "allow_remote": True})
    assert response.status_code == 200 and calls == [True]


def test_provider_repair_cannot_steal_reserved_source(monkeypatch):
    from app.config import Settings
    from app.services.mapping import OpenAICompatibleMappingProvider, MappingColumn, validate_recommendations

    provider = OpenAICompatibleMappingProvider(Settings(_env_file=None, ai_api_key="stub"))

    def item(field, source):
        return dict(target_field=field, source_column=source, confidence=0.7, explanation="test")

    replies = iter([[item("name", "Product"), item("price", "Unknown")], [item("price", "Product")]])
    monkeypatch.setattr(provider, "_request", lambda *_: next(replies))
    predictions = provider.suggest([MappingColumn(name="Product", inferred_type="text")])
    fields = {s.target_field: s for s in validate_recommendations(predictions, {"Product"})}
    assert fields["name"].source_column == "Product"
    assert fields["price"].source_column is None
    assert fields["price"].status == "needs_review"


def test_session_caps_count_and_blank_record_policy():
    from app.store import MAX_ACTIVE_DATASETS

    profile = upload("Product\nDesk\n\nChair\n")
    assert profile["skipped_blank_records"] == 1
    assert profile["row_count"] == 2
    for _ in range(MAX_ACTIVE_DATASETS):
        upload("Product\nTable\n")
    assert store.get_dataset(profile["upload_id"]) is None
    assert len(store.datasets) == MAX_ACTIVE_DATASETS


def test_demo_counts_and_coverage_are_distinct():
    from app.main import DEMO_CSV

    p = upload(DEMO_CSV.read_text(encoding="utf-8"))
    mappings = [{"target_field": k, "source_column": v["source_column"], "approved": True}
                for k, v in suggest(p).items() if v["source_column"]]
    result = client.post("/api/process", json={"upload_id": p["upload_id"], "mappings": mappings}).json()
    assert (result["total_rows"], result["accepted_rows"], result["quarantined_rows"]) == (4, 1, 3)
    assert result["quarantine_count"] == 5
    assert result["quality_score"] == 69
    assert result["mapping_coverage"] == 0.8
    assert len(download(result, "cleaned.csv")) == 4
    sparse = process("Product,Notes\nDesk,test\n")
    assert sparse["quality_score"] == 100 and sparse["mapping_coverage"] == 0.2


def test_currency_companion_is_approved_and_part_of_cache_key():
    data = "Product,Price,Currency\nA,5,USD\nB,5,EUR\nC,5,XYZ\nD,€5,USD\nE,5,\n"
    profile = upload(data)
    mappings = [
        {"target_field": "name", "source_column": "Product", "approved": True},
        {"target_field": "price", "source_column": "Price", "approved": True},
    ]
    payload = {"upload_id": profile["upload_id"], "mappings": mappings}
    excluded = client.post("/api/process", json=payload).json()
    assert "EXCLUDED_CURRENCY_COLUMN" in excluded["currency_warnings"]
    for invalid in ("Price", "Product", "Nonexistent"):
        mappings[1]["currency_column"] = invalid
        assert client.post("/api/process", json=payload).status_code == 422
    mappings[1]["currency_column"] = "Currency"
    result = client.post("/api/process", json=payload).json()
    rows = download(result, "cleaned.csv")
    assert [r["currency"] for r in rows] == ["USD", "EUR", "", "", ""]
    assert result["currency_warnings"] == ["MIXED_CURRENCY", "MISSING_CURRENCY"]
    assert result["quarantined_rows"] == 2
    assert [q["raw_value"] for q in result["quarantine"]] == ["XYZ", "5", "USD", "€5"]


def test_all_rows_validated_beyond_type_sample():
    result = process("Product,Stock\n" + "Desk,1\n" * 260 + "Chair,abc\n", stock="Stock")
    assert result["accepted_rows"] == 260
    assert result["quarantine"][0]["row_number"] == 261


def test_explicit_identifier_header_rejected_as_provider_name():
    from app.schemas import MappingColumn
    from app.services.mapping import OpenAICompatibleMappingProvider

    columns = [MappingColumn(name="Product Code", inferred_type="text")]
    item = {"target_field": "name", "source_column": "Product Code", "confidence": .99, "explanation": "guess"}
    valid, invalid = OpenAICompatibleMappingProvider._validate_items([item], columns)
    assert not valid and "name" in invalid


def test_ambiguous_dates_and_timestamps_use_complete_calendar_values():
    from app.services.dates import parse_date
    assert parse_date("September 14, 2024") == "2024-09-14"
    assert parse_date("2024-09-14 12:30:00+04:00") == "2024-09-14"
    assert parse_date("2024-09-14T25:05:00") is None
    assert parse_date("2024-09-14T12:30:00+01:95") is None
    assert parse_date("03/14/24") is None


@pytest.mark.parametrize("separator", [";", "\t", "|", ","])
def test_inconsistent_width_cannot_collapse_into_a_single_column(separator):
    data = "Product;Price\nDesk;12\nTable;24;extra\n".replace(";", separator)
    with pytest.raises(csv_service.CsvInputError, match="expected 2"):
        csv_service.parse_csv(data.encode(), "width.csv", 100, 10)


def test_quoted_carriage_returns_survive_both_csv_downloads():
    result = process('Product,Price\r"Desk\rLamp","bad\rvalue"\r', price="Price")
    assert result["total_rows"] == 1
    assert [r["name"] for r in download(result, "cleaned.csv")] == ["Desk\rLamp"]
    assert [r["raw_value"] for r in download(result, "quarantine.csv")] == ["bad\rvalue"]


def test_duplicate_product_and_competing_typo_are_not_confident_matches():
    suggestions = suggest(upload("Product,Product,Stock,Stok Count,Tax Rate\nA,B,2,3,10\n"))
    for field in ("name", "stock"):
        assert suggestions[field]["status"] == "needs_review"
        assert suggestions[field]["source_column"] is None
    assert suggestions["price"]["source_column"] is None


def test_companion_is_recoverable_for_every_rejected_price():
    p = upload("Product,PriceUSD,priceCurrency\nA,bad, USD \nB,-1,USD\nC,,CAD\nD,2,\nE,€1,\n")
    response = client.post("/api/process", json={"upload_id": p["upload_id"], "mappings": [
        {"target_field": "name", "source_column": "Product", "approved": True},
        {"target_field": "price", "source_column": "PriceUSD", "currency_column": "priceCurrency", "approved": True},
    ]})
    result = response.json()
    assert result["quarantined_rows"] == 4
    assert result["cleaned_preview"][3]["currency"] == "USD"
    assert [q["raw_value"] for q in download(result, "quarantine.json")] == [
        " USD ", "bad", "USD", "-1", "CAD", "", "€1",
    ]


def test_processed_result_expires_independently_of_upload():
    result = process("Product\nLamp\n")
    pid = result["process_id"]
    store.get_processed(pid).created_at -= timedelta(days=1)
    for suffix in ("cleaned.csv", "quarantine.csv", "quarantine.json", "validation.json"):
        assert client.get(f"/api/exports/{pid}/{suffix}").status_code == 404
    assert pid not in store.processed


def test_late_invalid_values_and_cache_overflow_preserve_every_record():
    data = "Product,Price,Stock\n" + "".join(f"Item {i},{i}.01,{i}\n" for i in range(2100))
    result = process(data + "A,bad,-1\nB,bad,-1\n", price="Price", stock="Stock")
    rows = download(result, "cleaned.csv")
    assert len(rows) == result["exported_rows"] == 2102
    assert [r["price"] for r in rows[:2100]] == [f"{i}.01" for i in range(2100)]
    assert [q["row_number"] for q in result["quarantine"]] == [2101, 2101, 2102, 2102]
    assert result["accepted_rows"] == 2100


def test_csv_writer_round_trips_exact_text_and_guards_formula_prefixes():
    from decimal import Decimal
    from app.services.transform import write_csv

    out = io.StringIO(newline="")
    write_csv(out, ["name", "sku", "price", "stock", "date", "currency"], [
        ['Café, "Blue"\r\nLamp', "00012", Decimal("0.00000001"), 2**63 - 1, None, "€"],
        ["  =SUM(1)", "\t@formula", Decimal("12.00"), 0, None, "$"],
    ])
    out.seek(0)
    assert list(csv.reader(out, strict=True))[1:] == [
        ['Café, "Blue"\r\nLamp', "00012", "0.00000001", "9223372036854775807", "", "€"],
        ["'  =SUM(1)", "'\t@formula", "12.00", "0", "", "$"],
    ]
