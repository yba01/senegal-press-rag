import os
from functools import lru_cache
from pathlib import Path
from typing import ClassVar

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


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
    muse_base_url = os.getenv("MUSE_BASE_URL", "").rstrip("/")
    muse_api_key = os.getenv("MUSE_API_KEY", "")
    muse_model = os.getenv("MUSE_MODEL", "")
    muse_timeout_seconds = float(os.getenv("MUSE_TIMEOUT_SECONDS", "60"))
    muse_max_tokens = int(os.getenv("MUSE_MAX_TOKENS", "300"))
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
