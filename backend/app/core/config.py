from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "LeadFlow API"
    LOG_LEVEL: str = "INFO"
    DATABASE_URL: str = f"sqlite:///{BACKEND_DIR / 'leadflow.db'}"

    # AI Extraction configuration (local by default; no paid API required)
    AI_PROVIDER: str = "auto"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1:8b"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Optional Official LinkedIn API token (only if user has approved permissions)
    LINKEDIN_ACCESS_TOKEN: str = ""

    # Screenshot OCR feature flag (requires local `tesseract` binary when enabled)
    ENABLE_TESSERACT_OCR: bool = False
    TESSERACT_CMD: str = "tesseract"

    # CORS limited strictly to local frontend origins
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


settings = Settings()
