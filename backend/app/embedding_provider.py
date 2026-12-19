import logging
from typing import Any

import httpx
import numpy as np

logger = logging.getLogger(__name__)


class EmbeddingProviderError(RuntimeError):
    pass


def embeddings_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/embeddings"):
        return base
    if base.endswith("/v1"):
        return f"{base}/embeddings"
    return f"{base}/v1/embeddings"


class OpenAICompatibleEmbeddingClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        expected_dimension: int,
    ):
        self.url = embeddings_url(base_url)
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.expected_dimension = expected_dimension

    def encode(
        self,
        texts: list[str],
        *,
        convert_to_numpy: bool = True,
        normalize_embeddings: bool = True,
    ) -> np.ndarray | list[list[float]]:
        if not (texts and self.model and self.expected_dimension > 0):
            raise EmbeddingProviderError("La configuration du service d'embedding est invalide.")

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    self.url,
                    headers=headers,
                    json={"model": self.model, "input": texts},
                )
                response.raise_for_status()
                entries: list[dict[str, Any]] = response.json()["data"]
                ordered = sorted(entries, key=lambda entry: entry["index"])
                if [entry["index"] for entry in ordered] != list(range(len(texts))):
                    raise EmbeddingProviderError("La réponse du service d'embedding est invalide.")
                vectors = np.asarray([entry["embedding"] for entry in ordered], dtype=np.float32)
        except httpx.HTTPStatusError as error:
            logger.warning("Embedding provider returned HTTP %d.", error.response.status_code)
            raise EmbeddingProviderError("Le service d'embedding est indisponible.") from error
        except httpx.TimeoutException as error:
            logger.warning("Embedding provider timed out.")
            raise EmbeddingProviderError("Le service d'embedding a dépassé le délai.") from error
        except httpx.RequestError as error:
            logger.warning("Embedding provider request failed (%s).", type(error).__name__)
            raise EmbeddingProviderError("Le service d'embedding est indisponible.") from error
        except (KeyError, IndexError, TypeError, ValueError) as error:
            logger.warning("Embedding provider returned an invalid response.")
            raise EmbeddingProviderError(
                "La réponse du service d'embedding est invalide."
            ) from error

        if (
            vectors.ndim != 2
            or vectors.shape != (len(texts), self.expected_dimension)
            or not np.isfinite(vectors).all()
        ):
            raise EmbeddingProviderError(
                "La dimension renvoyée par le service d'embedding ne correspond pas à l'index."
            )
        if normalize_embeddings:
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if np.any(norms == 0):
                raise EmbeddingProviderError("Le service d'embedding a renvoyé un vecteur nul.")
            vectors = vectors / norms
        return vectors if convert_to_numpy else vectors.tolist()
