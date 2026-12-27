"""Run with PYTHONPATH pointing to the backend revision under test."""
import json
import statistics
from pathlib import Path
from time import perf_counter

from app.services.csv_service import parse_csv
from app.services.mapping import MockMappingProvider

ROOT = Path(__file__).parent
FIELDS = ["name", "sku", "price", "stock", "date"]


def evaluate(cases):
    provider = MockMappingProvider()
    correct = recalled = positive = wrong = ambiguous = detected = abstain = nulls = review = 0
    errors, timings = [], []
    for case in cases:
        columns = parse_csv(case["csv"].encode(), "case.csv", 100, 100).columns
        result = {m.target_field: m for m in provider.suggest(columns)}
        for _ in range(100):
            start = perf_counter()
            provider.suggest(columns)
            timings.append((perf_counter() - start) * 1000)
        for field, label in zip(FIELDS, case["expected"], strict=True):
            item = result[field]
            actual = item.source_column
            candidates = [c.source_column for c in getattr(item, "candidates", [])] or [actual]
            assert all(c is None or c in {col.name for col in columns} for c in candidates)
            correct += actual == label
            if actual != label:
                errors.append([case["id"], field, actual, label])
            positive += label is not None
            recalled += label is not None and label in candidates[:3]
            wrong += item.status == "suggested" and actual != label
            nulls += label is None
            abstain += actual is None and label is None
            review += item.status != "suggested" or any(
                c.requires_review for c in getattr(item, "candidates", []) if c.source_column == actual)
            if field in case["ambiguous"]:
                ambiguous += 1
                detected += item.status == "needs_review" and actual is None
    return dict(top1=[correct, len(cases)*5], top3=[recalled, positive], wrong_auto=wrong,
                ambiguity=[detected, ambiguous], abstentions=[abstain, nulls], review=review,
                median_ms=round(statistics.median(timings), 4), failures=errors)


if __name__ == "__main__":
    golden = []
    for path in sorted((ROOT / "golden").glob("*.csv")):
        labels = json.loads(path.with_suffix(".expected.json").read_text(encoding="utf8"))
        golden.append(dict(id=path.stem, csv=path.read_text(encoding="utf8"),
                           expected=[labels["mapping"][f] for f in FIELDS],
                           ambiguous=[f for f in labels["needs_review"] if labels["mapping"][f] is None]))
    heldout = evaluate(json.loads((ROOT / "heldout/cases.json").read_text(encoding="utf8")))
    print(json.dumps({"golden": evaluate(golden), "heldout": heldout}))
    if (len(golden) != 9 or heldout["top1"][1] != 40 or heldout["top1"][0] < 35
            or heldout["top3"][0] < 24 or heldout["wrong_auto"]):
        raise SystemExit("Unexpected fixture count or regression against the frozen mapping baseline")
