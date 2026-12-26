"""Runtime configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings; secrets must be injected through the environment."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "nse-quant-platform"
    log_level: str = "INFO"
    database_url: str = Field(
        default="postgresql+psycopg://quant:quant@localhost:5432/quant",
        repr=False,
    )
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    data_dir: Path = Path("data")
    holidays_file: Path | None = None
    # Read-only market-data credentials. The Kite access token expires daily.
    kite_api_key: SecretStr | None = Field(default=None, repr=False)
    kite_api_secret: SecretStr | None = Field(default=None, repr=False)
    kite_access_token: SecretStr | None = Field(default=None, repr=False)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings instance."""

    return Settings()
