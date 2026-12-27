import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store

client = TestClient(app)
demo = Path(__file__).resolve().parents[2] / "demo/repair-studio.csv"


def start(data=None):
    p = client.post("/api/uploads", files={"file": ("supplier.csv", data or demo.read_bytes())}).json()
    mappings = client.post("/api/mappings/suggest", json={"upload_id": p["upload_id"]}).json()["mappings"]
    plan = [dict(target_field=m["target_field"], source_column=m["source_column"], approved=True)
            for m in mappings if m["source_column"]]
    return client.post("/api/process", json={"upload_id": p["upload_id"], "mappings": plan}).json()


def url(result, suffix):
    return f"/api/repairs/{result['process_id']}/{suffix}"


def edit(row=2, source="Stock", target="stock", value="9007199254740993"):
    return dict(row=row, source=source, target=target, value=value, reason="Verified on invoice")


def preview(result, edits):
    return client.post(url(result, "preview"), json={"edits": edits})


def approved(result, edits):
    impact = preview(result, edits).json()
    assert impact["preview_id"], impact
    return dict(edits=edits, preview_id=impact["preview_id"], approved=True)


def download(result):
    data = client.get(f"/api/exports/{result['process_id']}/cleaned.csv").text
    return list(csv.DictReader(io.StringIO(data)))


def test_multi_error_row_partial_then_full_and_restore():
    original = start()
    before = download(original)
    changes = [edit(), edit(2, "Product Name", "name", "Lamp")]
    impact = preview(original, changes).json()
    assert impact["valid"] == 2 and impact["accepted_gain"] == 0
    partial = client.post(url(original, "apply"), json=approved(original, changes)).json()
    assert partial["accepted_rows"] == original["accepted_rows"]
    assert download(partial)[1]["stock"] == "9007199254740993"
    assert download(partial)[0] == before[0]
    changes = [edit(2, "Record Date", "date", "2026-04-03"), edit(2, "Price USD", "price", "40.50")]
    impact = preview(partial, changes).json()
    assert impact["accepted_gain"] == 1
    result = client.post(url(partial, "apply"), json=approved(partial, changes)).json()
    assert result["quality_score"] == impact["projected"]
    assert result["quarantine_count"] == original["quarantine_count"] - 4
    rows = client.get(url(result, "report.json")).json()
    assert len(rows) == 4 and next(r["previous"] for r in rows if r["source"] == "Stock") == "-3"
    versions = client.get(url(result, "versions")).json()
    assert versions[2]["parent"] == partial["process_id"]
    frame = store.get_dataset(versions[0]["upload_id"]).frame
    assert frame.iloc[1]["Stock"] == "-3" and download(original) == before
    restored = client.post(url(result, "restore"), json={"version": original["process_id"], "approved": True}).json()
    assert restored["process_id"] != original["process_id"]
    assert download(restored) == before and download(result)[1]["price"] == "40.50"


@pytest.mark.parametrize("bad", [edit(0), edit(500), edit(1), edit(source="SKU"),
                                  edit(target="price"), edit(value=4), edit(value=""), edit(value="1"*1025)])
def test_invalid_reference_or_shape(bad):
    assert preview(start(), [bad]).status_code == 422


def test_negative_ambiguous_and_currency_conflict():
    original = start()
    edits = [edit(value="-6"), edit(2,"Record Date","date","04/03/2026"), edit(4,"Price USD","price","€19")]
    impact = preview(original, edits).json()
    assert impact["rejected"] == 3 and impact["preview_id"] is None
    assert not impact["accepted_gain"]


def test_approval_preview_and_racing_requests():
    original = start()
    payload = approved(original, [edit()])
    path = url(original, "apply")
    assert client.post(path, json={**payload, "approved": False}).status_code == 422
    assert client.post(path, json={**payload, "approved": 1}).status_code == 422
    assert client.post(path, json={**payload, "edits": [edit(value="4")]}).status_code == 409
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: client.post(path, json=payload).status_code, range(2))) == [200,409]
    assert client.post(path, json=payload).status_code == 409
    assert len(client.get(url(original,"versions")).json()) == 2


def test_reports_formula_and_original_evidence():
    original = start()
    change = edit(2,"Product Name","name","=SUM(A1)")
    change["reason"] = "@check"
    result = client.post(url(original,"apply"), json=approved(original,[change])).json()
    data = list(csv.DictReader(io.StringIO(client.get(url(result,"report.csv")).text)))
    assert data[0]["value"] == "'=SUM(A1)" and data[0]["reason"] == "'@check"
    assert download(result)[1]["name"] == "'=SUM(A1)"
    item = client.get(url(result,"issues?status=resolved")).json()["items"][0]
    assert item["raw_value"] == "" and item["corrected"] == "=SUM(A1)"


def test_paging_and_expiration():
    original = start(b"Product,Stock\n" + b"A,-1\n"*250)
    page = client.get(url(original,"issues?offset=240&limit=10")).json()
    assert page["total"] == 250 and page["items"][-1]["row_number"] == 250
    assert approved(original,[edit(250)])
    store.get_processed(original["process_id"]).created_at -= timedelta(days=1)
    assert preview(original,[edit(250)]).status_code == 404


def test_suggestions_are_review_only():
    original = start()
    page = client.get(url(original,"issues")).json()
    suggestions = [i["suggestion"] for i in page["items"] if i["suggestion"]]
    assert {s["proposal"] for s in suggestions} == {"40.50","USD 24.90","2026-03-12","12.50","10"}
    assert all(s["requires_review"] and s["evidence"] for s in suggestions)
    assert len(client.get(url(original,"versions")).json()) == 1


def test_boundaries_duplicate_and_foreign_version():
    original = start()
    assert preview(original, [edit(), edit()]).status_code == 422
    assert preview(original, [edit()] * 101).status_code == 422
    assert preview(original, [edit(value="x"*262145)]).status_code == 413
    foreign = start()
    assert client.post(url(original, "restore"), json={
        "version": foreign["process_id"], "approved": True,
    }).status_code == 422


def test_demo_reviewable_suggestions_pass_and_original_report_is_preserved():
    original = start()
    items = client.get(url(original, "issues")).json()["items"]
    edits = [edit(i["row_number"], i["source_column"], i["target_field"], i["suggestion"]["proposal"])
             for i in items if i["suggestion"]]
    result = client.post(url(original, "apply"), json=approved(original, edits)).json()
    assert result["accepted_rows"] == 4 and result["quarantine_count"] == 4
    assert client.get(url(original, "report.json")).json() == []
    assert client.get(url(result, "result")).json() == result


def test_restore_audit_includes_empty_original_and_version_bound():
    original = current = start()
    for _ in range(10):
        changes = [edit(2, "Product Name", "name", "Desk lamp")]
        current = client.post(url(current, "apply"), json=approved(current, changes)).json()
        current = client.post(url(current, "restore"), json={
            "version": original["process_id"], "approved": True,
        }).json()
    report = client.get(url(current, "report.json")).json()
    assert report[-1]["value"] == "" and report[-1]["status"] == "restored"
    assert client.post(url(current, "apply"), json=approved(current, [edit()])).status_code == 409
    assert len(client.get(url(current, "versions")).json()) == 21


def test_currency_companion_clears_linked_issue_without_inflating_quality():
    data = b"Product,Price USD,Currency\nLamp,14.90,EUR\n"
    upload = client.post("/api/uploads", files={"file": ("prices.csv", data)}).json()
    plan = [
        dict(target_field="name", source_column="Product", approved=True),
        dict(target_field="price", source_column="Price USD", currency_column="Currency", approved=True),
    ]
    original = client.post("/api/process", json={"upload_id": upload["upload_id"], "mappings": plan}).json()
    assert original["quarantine_count"] == 2 and original["quality_score"] == 50
    edits = [edit(1, "Currency", "currency", "USD")]
    result = client.post(url(original, "apply"), json=approved(original, edits)).json()
    assert result["quality_score"] == 100 and result["accepted_rows"] == 1
    assert download(result)[0]["price"] == "14.90"
    assert len(client.get(url(result, "report.json")).json()) == 1


def test_upload_eviction_expires_entire_chain_including_original_exports():
    original = start()
    result = client.post(url(original, "apply"), json=approved(original, [edit()])).json()
    upload = client.get(url(result, "versions")).json()[0]["upload_id"]
    with store.lock:
        store.datasets.pop(upload)
    for version in (original, result):
        assert client.get(url(version, "issues")).status_code == 404
        assert client.get(url(version, "report.json")).status_code == 404
        assert client.get(f"/api/exports/{version['process_id']}/cleaned.csv").status_code == 404
