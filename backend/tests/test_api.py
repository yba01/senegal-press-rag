from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


def test_health_does_not_claim_missing_index_is_loaded(monkeypatch):
    monkeypatch.setattr(main, "store", SimpleNamespace(loaded=False))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["index_loaded"] is False


def test_ready_does_not_require_embedding_provider_when_dense_retrieval_is_disabled(monkeypatch):
    settings = SimpleNamespace(
        app_env="production",
        dense_retrieval_enabled=False,
        guard_base_url="https://guard.example",
        guard_api_key="guard-key",
        guard_model="guard-model",
        llm_base_url="https://llm.example",
        llm_api_key="llm-key",
        llm_model="llm-model",
    )
    monkeypatch.setattr(main, "settings", settings)
    monkeypatch.setattr(main, "store", SimpleNamespace(loaded=True))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_chat_fails_closed_without_a_built_index(monkeypatch):
    monkeypatch.setattr(main, "store", SimpleNamespace(loaded=False))
    response = client.post("/api/v1/chat", json={"question": "Que dit le Code ?"})
    assert response.status_code == 503


def test_chat_rejects_unknown_payload_fields():
    response = client.post(
        "/api/v1/chat",
        json={"question": "Que dit le Code ?", "unexpected": "field"},
    )
    assert response.status_code == 422


def test_chat_returns_concise_answer_and_article_page_references(monkeypatch):
    source_text = "Article 178.- Long source text that must not be sent back to the browser. " * 20
    passage = {
        "chunk_id": "chunk-178",
        "article_number": "178",
        "article_label": "Article 178",
        "page_start": 46,
        "page_end": 47,
        "text": source_text,
    }

    class FakeStore:
        def __init__(self):
            self.loaded = True
            self.article_numbers = {"178"}

        @staticmethod
        def retrieve(*args, **kwargs):
            return [passage]

    class FakeGuard:
        @staticmethod
        async def is_safe(_text, _response_text=None):
            return True

    class FakeLLM:
        @staticmethod
        async def answer(_question, _passages):
            return "L’entreprise doit respecter les obligations prévues par le Code."

    monkeypatch.setattr(main, "store", FakeStore())
    monkeypatch.setattr(main, "guard", FakeGuard())
    monkeypatch.setattr(main, "llm", FakeLLM())

    response = client.post(
        "/api/v1/chat",
        json={"question": "Quelles obligations prévoit l’article 178 ?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"].endswith("Références : Article 178, p. 46, 47.")
    assert body["articles"] == [
        {
            "article_number": "178",
            "article_label": "Article 178",
            "source_title": "Code de la Presse du Sénégal",
            "pages": [46, 47],
        }
    ]
    assert source_text not in response.text
    assert "sources" not in body
    assert "explanation" not in body
