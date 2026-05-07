from __future__ import annotations
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings:
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://iris_user:iris_pass@localhost:5432/iris_db"
    )
    DATABASE_URL_SYNC: str = os.getenv(
        "DATABASE_URL_SYNC",
        "postgresql://iris_user:iris_pass@localhost:5432/iris_db"
    )
    CHROMA_DB_PATH: str = str(BASE_DIR / "chroma_db")
    OLLAMA_URL: str = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "mistral")
    SCAN_INTERVAL_SECONDS: int = int(os.getenv("SCAN_INTERVAL_SECONDS", "30"))
    RESIZE_SCALE: float = 0.5
    COSINE_THRESHOLD: float = 0.45
    MAX_FACES_PER_FRAME: int = 15
    DEBUG_CROPS_DIR: str = str(BASE_DIR / "debug_crops")
    SYSTEM_EMAIL: str = os.getenv("SYSTEM_EMAIL", "")
    SYSTEM_EMAIL_APP_PASSWORD: str = os.getenv("SYSTEM_EMAIL_APP_PASSWORD", "")
    EMAIL_ENABLED: bool = os.getenv("EMAIL_ENABLED", "false").lower() == "true"
    SCANS_WINDOW: int = int(os.getenv("SCANS_WINDOW", "3"))
    SCANS_REQUIRED: int = int(os.getenv("SCANS_REQUIRED", "2"))
    QR_TOKEN_TTL_SECONDS: int = int(os.getenv("QR_TOKEN_TTL_SECONDS", "30"))
    FALLBACK_TRIGGER_SECONDS: int = int(os.getenv("FALLBACK_TRIGGER_SECONDS", str(40 * 60)))
    QR_JWT_SECRET: str = os.getenv("QR_JWT_SECRET", "iris-local-dev-secret-change-me")
    DAILY_REPORT_HOUR: int = 17
    DAILY_REPORT_MINUTE: int = 0

settings = Settings()
