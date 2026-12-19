import numpy as np
import pytest

from app.embedding_provider import (
    EmbeddingProviderError,
    OpenAICompatibleEmbeddingClient,
    embeddings_url,
)


def test_embeddings_url_handles_base_and_full_endpoint():
    assert embeddings_url("https://example.test") == "https://example.test/v1/embeddings"
    assert embeddings_url("https://example.test/v1/") == "https://example.test/v1/embeddings"
    assert (
        embeddings_url("https://example.test/custom/embeddings")
        == "https://example.test/custom/embeddings"
    )


def test_remote_embeddings_are_ordered_and_normalized(monkeypatch):
    class FakeResponse:
        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {
                "data": [
                    {"index": 1, "embedding": [0.0, 2.0]},
                    {"index": 0, "embedding": [3.0, 0.0]},
                ]
            }

    class FakeClient:
        def __init__(self, timeout):
            assert timeout == 5

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        @staticmethod
        def post(url, *, headers, json):
            assert url == "https://example.test/v1/embeddings"
            assert headers == {"Authorization": "Bearer token"}
            assert json == {"model": "compatible-model", "input": ["first", "second"]}
            return FakeResponse()

    monkeypatch.setattr("app.embedding_provider.httpx.Client", FakeClient)
    client = OpenAICompatibleEmbeddingClient(
        "https://example.test/v1",
        "token",
        "compatible-model",
        5,
        expected_dimension=2,
    )

    vectors = client.encode(["first", "second"])

    np.testing.assert_allclose(vectors, [[1.0, 0.0], [0.0, 1.0]])


def test_remote_embeddings_reject_dimension_mismatch(monkeypatch):
    class FakeResponse:
        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {"data": [{"index": 0, "embedding": [1.0, 0.0]}]}

    class FakeClient:
        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        @staticmethod
        def post(*_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.embedding_provider.httpx.Client", FakeClient)
    client = OpenAICompatibleEmbeddingClient(
        "https://example.test",
        "",
        "compatible-model",
        5,
        expected_dimension=3,
    )

    with pytest.raises(EmbeddingProviderError, match="dimension"):
        client.encode(["first"])


def test_remote_embeddings_reject_duplicate_result_indices(monkeypatch):
    class FakeResponse:
        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {
                "data": [
                    {"index": 0, "embedding": [1.0, 0.0]},
                    {"index": 0, "embedding": [0.0, 1.0]},
                ]
            }

    class FakeClient:
        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        @staticmethod
        def post(*_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.embedding_provider.httpx.Client", FakeClient)
    client = OpenAICompatibleEmbeddingClient(
        "https://example.test",
        "",
        "compatible-model",
        5,
        expected_dimension=2,
    )

    with pytest.raises(EmbeddingProviderError, match="réponse"):
        client.encode(["first", "second"])
