"""Settings, read from environment variables.

In OpenShift these come from the `rag-config` ConfigMap (non-sensitive)
and the `rag-secrets` Secret (DB credentials, API keys).
"""
import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


@dataclass
class Settings:
    # --- database ---
    db_host: str = os.getenv("DB_HOST", "localhost")
    db_port: int = _int("DB_PORT", 5432)
    db_name: str = os.getenv("DB_NAME", "ragdb")
    db_user: str = os.getenv("DB_USER", "raguser")
    db_password: str = os.getenv("DB_PASSWORD", "")

    # --- LLM / embeddings (OpenAI-compatible API) ---
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "")  # optional
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    embedding_dim: int = _int("EMBEDDING_DIM", 1536)
    chat_model: str = os.getenv("CHAT_MODEL", "gpt-4o-mini")

    # --- retrieval / chunking ---
    top_k: int = _int("TOP_K", 5)
    chunk_size: int = _int("CHUNK_SIZE", 800)
    chunk_overlap: int = _int("CHUNK_OVERLAP", 150)
    max_upload_mb: int = _int("MAX_UPLOAD_MB", 10)

    # --- service auth: if empty, auth is disabled (local dev only) ---
    api_key: str = os.getenv("API_KEY", "")


settings = Settings()
