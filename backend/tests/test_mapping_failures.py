from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import MappingColumn, MappingSuggestion
from app.services.mapping import (
    MappingProviderInvalidResponse,
    MappingProviderUnavailable,
    MockMappingProvider,
    OpenAICompatibleMappingProvider,
)

client = TestClient(app)


def _upload():
    response = client.post(
        "/api/uploads",
        files={"file": ("sample.csv", b"Product,Price\nChair,12\n", "text/csv")},
    )
    return response.json()["upload_id"]


def test_mock_provider_returns_explicit_unmapped_fields():
    suggestions = MockMappingProvider().suggest([MappingColumn(name="Notes", inferred_type="text")])
    assert len(suggestions) == 5
    assert all(item.source_column is None for item in suggestions)
    assert all(item.status == "unmapped" and item.confidence == 0 for item in suggestions)


def test_mock_provider_marks_single_character_header_typo_for_human_review():
    suggestions = MockMappingProvider().suggest(
        [
            MappingColumn(name="Product", inferred_type="text"),
            MappingColumn(name="Unit Cost", inferred_type="number"),
            MappingColumn(name="Stok Count", inferred_type="number"),
        ]
    )
    stock = next(item for item in suggestions if item.target_field == "stock")
    assert stock.source_column == "Stok Count"
    assert stock.status == "needs_review"
    assert stock.confidence == 0.5
    assert "misspelling" in stock.explanation


def test_mock_provider_does_not_choose_between_multiple_typo_candidates():
    suggestions = MockMappingProvider().suggest(
        [
            MappingColumn(name="Stok Count", inferred_type="number"),
            MappingColumn(name="Stuck Count", inferred_type="number"),
        ]
    )
    stock = next(item for item in suggestions if item.target_field == "stock")
    assert stock.source_column is None
    assert stock.status == "needs_review"
    assert stock.confidence == 0


@pytest.mark.parametrize(
    "failure",
    [
        httpx.TimeoutException("provider timeout"),
        httpx.ConnectError("sensitive provider detail"),
    ],
)
def test_http_transport_failures_are_safe_502s_and_not_logged(monkeypatch, caplog, failure):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key="test-key", ai_base_url="https://provider.test/v1", ai_model="test-model", ai_timeout_seconds=4),
    )
    monkeypatch.setattr("app.services.mapping.httpx.post", lambda *args, **kwargs: (_ for _ in ()).throw(failure))
    monkeypatch.setattr("app.main.get_provider", lambda: OpenAICompatibleMappingProvider())

    response = client.post("/api/mappings/suggest", json={"upload_id": _upload()})

    assert response.status_code == 502
    assert "manual" in response.json()["detail"]
    assert "sensitive provider detail" not in caplog.text
    assert "test-key" not in caplog.text


def test_upstream_http_error_does_not_expose_body_or_key(monkeypatch, caplog):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key="test-key", ai_base_url="https://provider.test/v1", ai_model="test-model", ai_timeout_seconds=4),
    )

    def failed_response(url, **kwargs):
        return httpx.Response(
            503,
            text="sensitive provider detail",
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr("app.services.mapping.httpx.post", failed_response)
    monkeypatch.setattr("app.main.get_provider", lambda: OpenAICompatibleMappingProvider())
    response = client.post("/api/mappings/suggest", json={"upload_id": _upload()})

    assert response.status_code == 502
    assert "sensitive provider detail" not in response.text
    assert "sensitive provider detail" not in caplog.text
    assert "test-key" not in caplog.text


def test_malformed_provider_json_is_safe_502(monkeypatch, caplog):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key="test-key", ai_base_url="https://provider.test/v1", ai_model="test-model", ai_timeout_seconds=4),
    )

    def malformed_response(url, **kwargs):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{not-json; private row"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr("app.services.mapping.httpx.post", malformed_response)
    monkeypatch.setattr("app.main.get_provider", lambda: OpenAICompatibleMappingProvider())
    response = client.post("/api/mappings/suggest", json={"upload_id": _upload()})

    assert response.status_code == 200
    assert all(item["status"] == "needs_review" for item in response.json()["mappings"])
    assert "private row" not in response.text
    assert "private row" not in caplog.text


def test_invalid_mapping_status_and_overlong_explanation_are_rejected():
    with pytest.raises(ValueError):
        MappingSuggestion(
            source_column="Product",
            target_field="name",
            confidence=.9,
            explanation="Looks related.",
            status="unmapped",
        )
    with pytest.raises(ValueError):
        MappingSuggestion(
            source_column="Product",
            target_field="name",
            confidence=.9,
            explanation="x" * 1001,
        )
    with pytest.raises(ValueError):
        MappingSuggestion(
            source_column="Product",
            target_field="name",
            confidence=.9,
            explanation="Looks related.",
            suggested_transformation="exec",
        )


def test_mock_mapping_suggestions_do_not_require_provider_credentials(monkeypatch):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key=""),
    )
    suggestions = MockMappingProvider().suggest(
        [MappingColumn(name="Product Name", inferred_type="text")]
    )
    assert suggestions[0].source_column == "Product Name"


def test_provider_invalid_response_exception_has_no_provider_payload():
    error = MappingProviderInvalidResponse("ValidationError")
    assert "private row" not in str(error)


def test_provider_repairs_once_and_keeps_independent_valid_mappings(monkeypatch):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key="test-key"),
    )
    provider = OpenAICompatibleMappingProvider()
    calls = []
    responses = [
        [
            {"target_field": "name", "source_column": "Product", "confidence": .9, "explanation": "Valid"},
            {"target_field": "price", "source_column": "Wrong", "confidence": .8, "explanation": "Invalid"},
        ],
        [
            {"target_field": "name", "source_column": "Product", "confidence": .9, "explanation": "Valid"},
            {"target_field": "price", "source_column": "Cost", "confidence": .8, "explanation": "Repaired"},
        ],
    ]

    def request(_settings, prompt):
        calls.append(prompt)
        return responses.pop(0)

    monkeypatch.setattr(provider, "_request", request)
    suggestions = provider.suggest(
        [MappingColumn(name="Product", inferred_type="text"), MappingColumn(name="Cost", inferred_type="number")]
    )

    by_target = {item.target_field: item for item in suggestions}
    assert len(calls) == 2
    assert "unknown source column" in calls[1]
    assert by_target["name"].source_column == "Product"
    assert by_target["price"].source_column == "Cost"
    assert by_target["sku"].status == "needs_review"


def test_provider_failed_repair_uses_review_fallback_without_retry_loop(monkeypatch):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key="test-key"),
    )
    provider = OpenAICompatibleMappingProvider()
    calls = []

    def request(_settings, prompt):
        calls.append(prompt)
        return [{"target_field": "name", "source_column": "not-a-column", "confidence": .9, "explanation": "Bad"}]

    monkeypatch.setattr(provider, "_request", request)
    suggestions = provider.suggest([MappingColumn(name="Product", inferred_type="text")])
    assert len(calls) == 2
    assert all(item.status == "needs_review" for item in suggestions)
    assert all(item.source_column is None for item in suggestions)


def test_provider_validation_rejects_unknown_targets_and_unsupported_operations():
    columns = [MappingColumn(name="Product", inferred_type="text")]
    invalid_items = [
        {"target_field": "custom_field", "source_column": "Product", "confidence": .9, "explanation": "Bad target"},
        {"target_field": "name", "source_column": "Product", "confidence": .9, "explanation": "Bad operation", "suggested_transformation": "exec"},
        {"target_field": "name", "source_column": "Product", "confidence": .9, "explanation": "Wrong field operation", "suggested_transformation": "parse_date"},
    ]
    for item in invalid_items:
        valid, invalid = OpenAICompatibleMappingProvider._validate_items([item], columns)
        assert valid == {}
        assert "__error__" in invalid


def test_real_provider_requires_configured_key_without_network(monkeypatch):
    monkeypatch.setattr(
        "app.services.mapping.get_settings",
        lambda: SimpleNamespace(ai_api_key=""),
    )
    with pytest.raises(MappingProviderUnavailable, match="AI_API_KEY"):
        OpenAICompatibleMappingProvider().suggest([MappingColumn(name="Product", inferred_type="text")])
