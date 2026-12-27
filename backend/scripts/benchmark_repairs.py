"""Local in-process HTTP timings. Run in a fresh mock-provider process."""
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.main import app
from app.store import store

client = TestClient(app)


def run(n):
    store.datasets.clear()
    store.processed.clear()
    data = b"Product,Price,Stock,Date\n" + (
        b"Desk,14.99,1O,2026-04-05\n" + b"Desk,14.99,10,2026-04-05\n" * 99
    ) * (n // 100)
    upload = client.post("/api/uploads", files={"file": ("test.csv", data)}).raise_for_status().json()
    plan = [{"source_column": c, "target_field": t, "approved": True}
            for c, t in zip(["Product","Price","Stock","Date"], ["name","price","stock","date"])]
    base = client.post("/api/process", json=dict(upload_id=upload["upload_id"], mappings=plan)).raise_for_status().json()
    timings = []

    def call(result, action, payload=None):
        url = f"/api/repairs/{result['process_id']}/{action}"
        start = perf_counter()
        response = client.post(url, json=payload) if payload else client.get(url)
        body = response.raise_for_status().json()
        timings.append(round(1000*(perf_counter()-start), 1))
        return body

    page = call(base, "issues")
    assert page["total"] == n // 100
    edits = [dict(row=1, source="Stock", target="stock", value="10")]
    impact = call(base, "preview", dict(edits=edits))
    assert impact["accepted_gain"] == 1
    new = call(base, "apply", dict(edits=edits, approved=True, preview_id=impact["preview_id"]))
    assert new["accepted_rows"] == n - n // 100 + 1
    restored = call(new, "restore", dict(version=base["process_id"], approved=True))
    assert restored["accepted_rows"] == base["accepted_rows"]
    print(n, timings, flush=True)


if __name__ == "__main__":
    for size in (1000, 10000, 100000):
        run(size)

    if sys.platform == "win32":
        # PROCESS_MEMORY_COUNTERS has two DWORDs followed by eight SIZE_T fields.
        import ctypes as ct
        class Counters(ct.Structure):
            _fields_ = [("size", ct.c_ulong), ("faults", ct.c_ulong),
                        ("peak", ct.c_size_t), ("other", ct.c_size_t * 7)]

        counters = Counters()
        counters.size = ct.sizeof(counters)
        if ct.windll.psapi.GetProcessMemoryInfo(ct.c_void_p(-1), ct.byref(counters), counters.size):
            print("Cumulative process peak working set (MiB)", round(counters.peak / 2**20, 1))
