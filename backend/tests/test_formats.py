from datetime import datetime
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH

from app.main import app
from app.store import store

client = TestClient(app)
demo = Path(__file__).parents[2]/"demo"


def post(data, name="test.json", query="", endpoint="uploads"):
    return client.post("/api/"+endpoint+query, files={"file":(name,data)})


def save(book):
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def process(profile):
    plan = client.post("/api/mappings/suggest", json={"upload_id":profile["upload_id"]}).json()
    mappings = [dict(target_field=m["target_field"],source_column=m["source_column"],approved=True)
                for m in plan["mappings"] if m["source_column"]]
    return client.post("/api/process",json=dict(upload_id=profile["upload_id"],mappings=mappings)).raise_for_status().json()


def test_equivalent_formats_and_repair_round_trip():
    results = []
    for name in ("repair-studio.csv","supplier.json","supplier.xlsx"):
        profile = post((demo/name).read_bytes(),name,"?sheet=Inventory" if name.endswith("xlsx") else "").raise_for_status().json()
        original = process(profile)
        results.append(original["quarantine"])
        path = "/api/repairs/"+original["process_id"]
        edits = [dict(row=2,source="Stock",target="stock",value="7")]
        preview = client.post(path+"/preview",json=dict(edits=edits)).json()
        revised = client.post(path+"/apply",json=dict(edits=edits,approved=True,preview_id=preview["preview_id"])).json()
        out = "/api/exports/"+revised["process_id"]+"/cleaned."
        assert client.get(out+"json").json()[1]["stock"] == "7"
        assert load_workbook(BytesIO(client.get(out+"xlsx").content)).active["D3"].value == "7"
        restored = client.post("/api/repairs/"+revised["process_id"]+"/restore",
                               json=dict(version=original["process_id"],approved=True)).json()
        assert restored["quarantine"] == original["quarantine"]
    assert results[0] == results[1] == results[2] and len(results[0])==9


@pytest.mark.parametrize("epoch",[MAC_EPOCH,WINDOWS_EPOCH])
def test_select_sheet_header_dates_and_duplicate_headers(epoch):
    book=Workbook()
    book.epoch=epoch
    ws=book.create_sheet("Stock")
    ws.merge_cells("A1:B1")
    ws.append(["SKU","SKU","Date","Qty"])
    ws.append(["0008","B",datetime(2026,1,2),4])
    data=save(book)
    assert post(data,"a.xlsx").status_code==400
    assert post(data,"a.xlsx","?sheet=Sheet").status_code==400
    info=post(data,"a.xlsx","?sheet=Stock&header=2","workbooks").json()
    assert info["merged"] and info["sheets"]==["Sheet","Stock"]
    p=post(data,"a.xlsx","?sheet=Stock&header=2").json()
    assert p["duplicate_headers"]==["SKU","SKU_2"]
    assert p["preview"][0]["SKU"]=="0008" and p["preview"][0]["Date"].startswith("2026-01-02")


def test_formula_malformed_and_limits():
    book=Workbook()
    book.active.append(["Name"])
    book.active.append(["=1+2"])
    assert "Formula" in post(save(book),"a.xlsx","?sheet=Sheet").json()["detail"]
    assert post(b"PKinvalid","a.xlsx").status_code==400
    book.active["A2"]="Desk"
    book.active["CZ1"]="wide"
    assert post(save(book),"a.xlsx","?sheet=Sheet").status_code==400
    assert post(b'[{"x":"'+b'x'*32768+b'"}]').status_code==400


@pytest.mark.parametrize("data",['[{"x":1,"x":2}]','[{"x":[1]}]','[{"x":{"a":0}}]','[{"x":NaN}]',
                                 '[{"a":Infinity}]','[1]','{}','[{','[]'])
def test_bad_json(data):
    assert post(data.encode()).status_code==400


def test_exact_json_and_safe_excel_text():
    data='[{"Product Name":"=1+1","SKU":"001","Price":123456789012345678.91},{"Product Name":"茶","Price":null}]'
    p=post(data.encode()).json()
    assert store.get_dataset(p["upload_id"]).frame.iloc[1]["SKU"]==""
    result=process(p)
    path="/api/exports/"+result["process_id"]+"/cleaned."
    assert client.get(path+"json").json()[0]["price"]=="123456789012345678.91"
    ws=load_workbook(BytesIO(client.get(path+"xlsx").content)).active
    assert ws["A2"].data_type=="s" and ws["A2"].value=="=1+1"
    assert ws["B2"].value=="001" and ws.freeze_panes=="A2"


def test_sheet_reference_integrity_and_session_check():
    from zipfile import ZipFile
    book=Workbook()
    book.active.append(["Product","Price"])
    book.active.append(["Lamp",0.000001])
    data=save(book)
    profile=post(data,"test.xlsx","?sheet=Sheet").raise_for_status().json()
    assert profile["preview"][0]["Price"]=="0.000001"
    url="/api/uploads/"+profile["upload_id"]
    assert client.head(url).status_code==200
    with store.lock:
        store.datasets.pop(profile["upload_id"])
    assert client.head(url).status_code==404
    malformed=BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(malformed,"w") as out:
        for name in source.namelist():
            body=source.read(name)
            if name.endswith("sheet1.xml"):
                body=body.replace(b'r="B2"',b'r="A2"')
            out.writestr(name,body)
    assert post(malformed.getvalue(),"bad.xlsx","?sheet=Sheet").status_code==400
    assert post(b'[ {"name":"Desk"} ]',"data.csv").status_code==400
