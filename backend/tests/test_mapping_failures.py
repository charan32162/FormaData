from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import MappingColumn, MappingSuggestion
from app.services.mapping import (
    MappingProviderInvalidResponse,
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
    assert len(suggestions) == 4
    assert all(item.source_column is None for item in suggestions)
    assert all(item.status == "unmapped" and item.confidence == 0 for item in suggestions)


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
        lambda: SimpleNamespace(ai_api_key="test-key", ai_base_url="https://provider.test/v1", ai_model="test-model"),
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
        lambda: SimpleNamespace(ai_api_key="test-key", ai_base_url="https://provider.test/v1", ai_model="test-model"),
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
        lambda: SimpleNamespace(ai_api_key="test-key", ai_base_url="https://provider.test/v1", ai_model="test-model"),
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

    assert response.status_code == 502
    assert "private row" not in response.text
    assert "private row" not in caplog.text


def test_invalid_mapping_status_and_overlong_explanation_are_rejected():
    with pytest.raises(ValueError):
        MappingSuggestion(
            source_column="Product",
            target_field="product_name",
            confidence=.9,
            explanation="Looks related.",
            status="unmapped",
        )
    with pytest.raises(ValueError):
        MappingSuggestion(
            source_column="Product",
            target_field="product_name",
            confidence=.9,
            explanation="x" * 1001,
        )


def test_provider_invalid_response_exception_has_no_provider_payload():
    error = MappingProviderInvalidResponse("ValidationError")
    assert "private row" not in str(error)
