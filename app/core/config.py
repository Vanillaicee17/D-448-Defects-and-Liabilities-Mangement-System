"""Centralised, validated application settings (loaded once from the environment)."""
import os

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


class Settings:
    def __init__(self) -> None:
        self.env = os.getenv("APP_ENV", "development")

        # --- Security -------------------------------------------------------
        self.secret_key = os.getenv("SECRET_KEY", "")
        if len(self.secret_key) < 32:
            raise RuntimeError(
                "SECRET_KEY must be set to a random value of at least 32 characters "
                "(generate one with `openssl rand -hex 32`)."
            )
        self.jwt_algorithm = "HS256"
        self.access_token_expire_min = _int("ACCESS_TOKEN_EXPIRE_MIN", 30)
        self.refresh_token_expire_days = _int("REFRESH_TOKEN_EXPIRE_DAYS", 7)
        self.login_max_attempts = _int("LOGIN_MAX_ATTEMPTS", 5)
        self.login_window_s = _int("LOGIN_WINDOW_S", 300)
        self.cors_origins = [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
            if o.strip()
        ]

        # --- Database -------------------------------------------------------
        self.database_url = os.getenv("DATABASE_URL", "")
        if not self.database_url:
            raise RuntimeError("DATABASE_URL must be set.")

        # Optional bootstrap admin (never hard-coded).
        self.admin_email = os.getenv("ADMIN_EMAIL")
        self.admin_password = os.getenv("ADMIN_PASSWORD")

        # --- Ingestion limits (DoS protection) ------------------------------
        self.max_upload_bytes = _int("MAX_UPLOAD_MB", 10) * 1024 * 1024
        self.max_pdf_pages = _int("MAX_PDF_PAGES", 10)
        self.max_email_attachments = _int("MAX_EMAIL_ATTACHMENTS", 5)
        self.ocr_dpi = _int("OCR_DPI", 200)
        self.ocr_timeout_s = _int("OCR_TIMEOUT_S", 120)
        self.max_concurrent_ingestions = _int("MAX_CONCURRENT_INGESTIONS", 2)

        # --- LLM (local Ollama: documents never leave the host) -------------
        self.ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        # llama3.1+ is required for native tool calling (used by the query assistant).
        self.ollama_model = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
        self.llm_timeout_s = _float("LLM_TIMEOUT_S", 90)
        self.llm_max_input_chars = _int("LLM_MAX_INPUT_CHARS", 12000)
        self.review_threshold = _float("REVIEW_CONFIDENCE_THRESHOLD", 0.75)

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"


settings = Settings()
