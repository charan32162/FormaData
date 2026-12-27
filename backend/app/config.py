from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "FormaData API"
    cors_origins: str = "http://localhost:5173"
    max_upload_bytes: int = 10 * 1024 * 1024
    max_rows: int = 100_000
    max_columns: int = 100
    session_ttl_minutes: int = 30
    ai_provider: str = "mock"
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = Field(default=30, gt=0, le=120)

    formadata_db_host: str = Field(default="127.0.0.1", min_length=1)
    formadata_db_port: int = Field(default=55432, ge=1, le=65535)
    formadata_db_user: str = Field(default="formadata", min_length=1)
    formadata_db_name: str = Field(default="formadata", min_length=1)
    formadata_db_password: SecretStr | None = None
    formadata_db_pool_size: int = Field(default=5, ge=1, le=50)
    formadata_db_max_overflow: int = Field(default=2, ge=0, le=50)
    formadata_db_timeout: int = Field(default=5, ge=2, le=60)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
