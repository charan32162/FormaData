import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.db import session as db
from app.main import app


def test_csv_workflow_has_no_database_dependency(monkeypatch):
    monkeypatch.setattr(db, "get_engine", lambda: None)
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.get("/api/ready").json() == {"status": "ok", "database": "disabled"}
        response = client.post("/api/uploads", files={"file": ("test.csv", b"Product\nDesk\n")})
        assert response.status_code == 200


def test_database_settings_are_bounded_and_password_is_masked():
    settings = Settings(_env_file=None, formadata_db_password="temporary /@#% value")
    engine = db.build_engine(settings)
    try:
        assert engine.dialect.name == "postgresql" and engine.dialect.driver == "psycopg"
        assert engine.url.password == "temporary /@#% value"
        assert "temporary" not in repr(engine) + repr(settings)
        assert engine.pool.size() == settings.formadata_db_pool_size
    finally:
        engine.dispose()
    with pytest.raises(ValidationError):
        Settings(_env_file=None, formadata_db_pool_size=0)
    with pytest.raises(ValueError, match="FORMADATA_DB_PASSWORD"):
        db.build_engine(Settings(_env_file=None, formadata_db_password=""))
