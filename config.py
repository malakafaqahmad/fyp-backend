import os
# Disable ChromaDB telemetry early
os.environ["ANONYMIZED_TELEMETRY"] = "False"

from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    LLM_MODEL: str = "qwen3:0.6b"
    EMBED_MODEL: str = "qwen3-embedding:0.6b"
    CHROMA_PERSIST_DIR: str = "./chroma_data"
    BLACKLIST_FILE: str = "./blacklist.json"
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 64
    OLLAMA_TIMEOUT: float | None = None
    CORS_ORIGINS: list = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Vector DB
    CHROMA_PERSIST_DIR: str = "chroma_data"
    EMBED_MODEL: str = "qwen3-embedding:0.6b"
    TOP_K_RESULTS: int = 5

    # Postgres / Multi-tenancy
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Zoom Credentials (from Integrations)
    ZOOM_ACCOUNT_ID: str = ""
    ZOOM_CLIENT_ID: str = ""
    ZOOM_CLIENT_SECRET: str = ""
    ZOOM_SECRET_TOKEN: str = ""

    # Gmail Credentials
    GMAIL_USER: str = ""
    GMAIL_APP_PASSWORD: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
