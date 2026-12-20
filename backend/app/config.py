import os
from functools import lru_cache
from pathlib import Path
from typing import ClassVar

from dotenv import dotenv_values, load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
RENDER_SECRET_ENV_FILE = Path("/etc/secrets/.env")
_PROVIDER_CONFIG_KEYS = (
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_TIMEOUT_SECONDS",
    "LLM_MAX_TOKENS",
    "LLAMA_GUARD_BASE_URL",
    "LLAMA_GUARD_API_KEY",
    "LLAMA_GUARD_MODEL",
    "LLAMA_GUARD_TIMEOUT_SECONDS",
    "EMBEDDING_BASE_URL",
    "EMBEDDING_API_KEY",
    "EMBEDDING_API_MODEL",
    "EMBEDDING_TIMEOUT_SECONDS",
)
load_dotenv(ROOT_DIR / ".env")


def _load_render_secret_file() -> None:
    if not RENDER_SECRET_ENV_FILE.is_file():
        return
    secret_values = dotenv_values(RENDER_SECRET_ENV_FILE)
    for key in _PROVIDER_CONFIG_KEYS:
        value = secret_values.get(key)
        if value:
            os.environ[key] = value


_load_render_secret_file()


def _path_from_env(name: str, default: str) -> Path:
    value = Path(os.getenv(name, default))
    return value if value.is_absolute() else ROOT_DIR / value


class Settings:
    app_name = os.getenv("APP_NAME", "senegal-press-rag")
    api_prefix = os.getenv("API_PREFIX", "/api/v1")
    app_env = os.getenv("APP_ENV", "development")
    pdf_path = _path_from_env("PDF_PATH", "code-presse-senegal.pdf")
    index_dir = _path_from_env("INDEX_DIR", "backend/artifacts/v1")
    index_version = os.getenv("INDEX_VERSION", "v1")
    embedding_model = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
    embedding_device = os.getenv("EMBEDDING_DEVICE", "cpu")
    embedding_batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "16"))
    embedding_base_url = os.getenv("EMBEDDING_BASE_URL", "").rstrip("/")
    embedding_api_key = os.getenv("EMBEDDING_API_KEY", "")
    embedding_api_model = os.getenv("EMBEDDING_API_MODEL", embedding_model)
    embedding_timeout_seconds = float(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "20"))
    dense_retrieval_enabled = os.getenv("DENSE_RETRIEVAL_ENABLED", "true").casefold() == "true"
    reranker_model = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
    rerank_enabled = os.getenv("RERANK_ENABLED", "false").casefold() == "true"
    llm_base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
    llm_api_key = os.getenv("LLM_API_KEY", "")
    llm_model = os.getenv("LLM_MODEL", "")
    llm_timeout_seconds = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
    llm_max_tokens = int(os.getenv("LLM_MAX_TOKENS", "300"))
    guard_base_url = os.getenv("LLAMA_GUARD_BASE_URL", "").rstrip("/")
    guard_api_key = os.getenv("LLAMA_GUARD_API_KEY", "")
    guard_model = os.getenv("LLAMA_GUARD_MODEL", "")
    guard_timeout_seconds = float(os.getenv("LLAMA_GUARD_TIMEOUT_SECONDS", "20"))
    max_question_chars = int(os.getenv("MAX_QUESTION_CHARS", "2000"))
    rate_limit_per_minute = int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))
    min_dense_score = float(os.getenv("MIN_DENSE_SCORE", "0.35"))
    min_lexical_score = float(os.getenv("MIN_LEXICAL_SCORE", "1.0"))
    dense_top_k = int(os.getenv("DENSE_TOP_K", "10"))
    bm25_top_k = int(os.getenv("BM25_TOP_K", "10"))
    fusion_top_k = int(os.getenv("FUSION_TOP_K", "12"))
    rerank_top_k = int(os.getenv("RERANK_TOP_K", "3"))
    cors_origins: ClassVar[list[str]] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
