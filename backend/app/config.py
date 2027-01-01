from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
    )

    app_env: Literal["development", "production"] = "development"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @field_validator("cors_origins")
    @classmethod
    def exact_cors_origins(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("Configure at least one exact CORS origin")
        for value in values:
            parsed = urlsplit(value)
            if (
                "*" in value or parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment
                or parsed.netloc != parsed.netloc.lower()
            ):
                raise ValueError("CORS_ORIGINS must contain exact HTTP(S) origins without wildcards or paths")
        return values

    @model_validator(mode="after")
    def production_requires_https(self) -> "Settings":
        if self.app_env == "production" and any(not origin.startswith("https://") for origin in self.cors_origins):
            raise ValueError("Production CORS_ORIGINS must use HTTPS")
        return self

    tesseract_cmd: Path | None = None
    tesseract_lang: str = Field(default="eng", pattern=r"^[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*$")


    ml_enabled: bool = True
    ml_model_path: Path = BACKEND_ROOT / "ml" / "artifacts" / "selected.joblib"
    ml_assets_path: Path = BACKEND_ROOT / "ml" / "assets" / "minilm"
    concern_model_enabled: bool = False
    concern_model_path: Path = BACKEND_ROOT / "ml" / "artifacts" / "concern.joblib"

    api_analysis_per_minute: int = Field(default=120, ge=1, le=100000)
    api_upload_per_minute: int = Field(default=60, ge=1, le=100000)
    api_global_per_minute: int = Field(default=600, ge=1, le=100000)
    analysis_workers: int = Field(default=4, ge=1, le=8)
    analysis_queue: int = Field(default=4, ge=0, le=16)
    extraction_workers: int = Field(default=2, ge=1, le=4)
    extraction_queue: int = Field(default=2, ge=0, le=8)


settings = Settings()
