import os

from app import config


def test_render_secret_file_overrides_only_provider_credentials(monkeypatch, tmp_path):
    secret_file = tmp_path / ".env"
    secret_file.write_text(
        "LLM_API_KEY=groq-test-key\n"
        "LLAMA_GUARD_API_KEY=nvidia-test-key\n"
        "APP_ENV=development\n"
        "DENSE_RETRIEVAL_ENABLED=true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "RENDER_SECRET_ENV_FILE", secret_file)
    monkeypatch.setenv("LLM_API_KEY", "old-render-key")
    monkeypatch.delenv("LLAMA_GUARD_API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DENSE_RETRIEVAL_ENABLED", "false")

    config._load_render_secret_file()

    assert os.environ["LLM_API_KEY"] == "groq-test-key"
    assert os.environ["LLAMA_GUARD_API_KEY"] == "nvidia-test-key"
    assert os.environ["APP_ENV"] == "production"
    assert os.environ["DENSE_RETRIEVAL_ENABLED"] == "false"
