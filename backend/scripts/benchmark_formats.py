"""Synthetic repeated inventory. Run with PYTHONPATH=backend and AI_PROVIDER=mock."""
import gc
import io
import json
from statistics import median
from time import perf_counter
from unittest.mock import patch

from openpyxl import Workbook
from app.schemas import ApprovedMapping
from app.services import csv_service
from app.services.formats import ingest, excel
from app.services.mapping import MockMappingProvider
from app.services.transform import process_frame, write_csv
from app.store import store


def source(n, ext):
    keys = ["Product", "SKU", "Price", "Stock", "Date"]
    row = ["Desk", "00042", "24.90", "15", "2026-01-01"]
    if ext == "csv":
        return (",".join(keys)+"\n"+(",".join(row)+"\n")*n).encode()
    if ext == "json":
        return json.dumps([dict(zip(keys,row))]*n,separators=(",",":")).encode()
    book=Workbook(write_only=True)
    ws=book.create_sheet("Stock")
    ws.append(keys)
    for _ in range(n):
        ws.append(row)
    stream=io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def run(data, ext):
    store.datasets.clear()
    gc.collect()
    timings={}
    def measure(key, fn, *args):
        start=perf_counter()
        result=fn(*args)
        timings[key]=(perf_counter()-start)*1000
        return result

    profile=csv_service.build_profile
    with patch.object(csv_service,"build_profile",lambda *args:measure("profile",profile,*args)):
        p=measure("import",ingest,data,"supplier."+ext,100000,100,"Stock")
    timings["parse"]=timings.pop("import")-timings["profile"]
    mapped=measure("mapping",MockMappingProvider().suggest,p.columns)
    assert all(m.source_column for m in mapped)
    plan=[ApprovedMapping(target_field=m.target_field,source_column=m.source_column,approved=True) for m in mapped]
    result=measure("clean_validate",process_frame,store.get_dataset(p.upload_id).frame,plan)
    assert result.report["accepted_rows"]==p.row_count
    frame=result.cleaned
    if ext=="csv":
        measure("export",write_csv,io.StringIO(),frame.columns,frame.itertuples(index=False,name=None))
    elif ext=="xlsx":
        measure("export",excel,frame)
    else:
        from app.api.exports import json_chunks
        measure("export",lambda: "".join(json_chunks(frame)))
    return timings


if __name__=="__main__":
    for n in (1000,10000,100000):
        for ext in ("csv","json","xlsx"):
            data=source(n,ext)
            assert len(data)<=10485760
            trials=[run(data,ext) for _ in range(3)]
            print(n,ext,{k:round(median(t[k] for t in trials),2) for k in trials[0]},flush=True)

    try:
        import psutil
        print("Process peak MiB",round(psutil.Process().memory_info().peak_wset/2**20,1))
    except (AttributeError,ImportError):
        pass
