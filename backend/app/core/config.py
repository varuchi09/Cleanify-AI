from typing import Optional

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )

    PROJECT_NAME: str = "AI Data Cleaning Assistant"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # CORS - comma-separated in env (BACKEND_CORS_ORIGINS), defaults to local dev
    BACKEND_CORS_ORIGINS_RAW: str = Field(
        default="http://localhost:3000,http://localhost:3001,http://127.0.0.1:3000",
        validation_alias=AliasChoices(
            "BACKEND_CORS_ORIGINS_RAW", "BACKEND_CORS_ORIGINS"
        ),
    )

    @property
    def BACKEND_CORS_ORIGINS(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.BACKEND_CORS_ORIGINS_RAW.split(",")
            if origin.strip()
        ]

    # File upload
    MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100MB
    ALLOWED_EXTENSIONS: set[str] = {".csv", ".xlsx", ".xls", ".json"}

    # AI Model settings
    OPENROUTER_API_KEY: Optional[str] = None
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "export OPENROUTER_API_KEY=sk-or-v1-..."


settings = Settings()