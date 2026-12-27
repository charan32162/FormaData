from app.schemas import MappingColumn
from app.services.mapping import MockMappingProvider


def rank(*names, samples=("12", "23"), kind="number"):
    columns = [MappingColumn(name=n, inferred_type=kind, sample_values=list(samples)) for n in names]
    return {m.target_field: m for m in MockMappingProvider().suggest(columns)}


def test_cap_and_abstention():
    price = rank("Unit Cost", "Retail", "Price", "Selling Price", "Tax Rate")["price"]
    assert price.source_column is None and price.status == "needs_review"
    assert [c.source_column for c in price.candidates] == ["Retail", "Price", "Unit Cost"]
    assert all(c.requires_review and c.explanation and c.method for c in price.candidates)


def test_negative_evidence():
    fields = rank("Supplier Name", "Product Code", "Shipping Cost", "Reserved Qty")
    assert fields["sku"].source_column == "Product Code"
    assert "identifier" in fields["name"].explanation
    assert not any(fields[f].candidates for f in ("name", "stock", "price"))


def test_sample_bounds_and_mixed_warning():
    price = rank("UnitCost", samples=("3", "unknown", "2", "private"))["price"]
    candidate = price.candidates[0]
    assert "2/3" in candidate.explanation and candidate.warnings and candidate.requires_review
    assert candidate.score == .65
    assert rank("Price", samples=("unknown",))["price"].source_column is None


def test_type_hint_and_fuzzy():
    assert rank("QOH")["stock"].confidence > rank("QOH", kind="text")["stock"].confidence
    typo = rank("Quantty")["stock"]
    assert typo.candidates[0].method == "typo" and typo.status == "needs_review"


def test_competing_roles_require_manual_selection():
    fields = rank("Stock Price")
    assert all(fields[k].status == "needs_review" and not fields[k].source_column for k in ("stock", "price"))


def test_duplicate_headers_are_explicit_after_disambiguation():
    from app.services.csv_service import parse_csv
    assert parse_csv(b"Product,Product_2\nA,B", "file.csv", 10, 10).duplicate_headers == []
    assert parse_csv(b"Product, Product ,Price\nA,B,3", "file.csv", 10, 10).duplicate_headers == [
        "Product", "Product_2"
    ]
