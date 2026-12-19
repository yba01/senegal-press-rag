import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from app.embedding_provider import OpenAICompatibleEmbeddingClient

TOKEN_PATTERN = re.compile(r"\w+", flags=re.UNICODE)


def tokenize(text: str) -> list[str]:
    return TOKEN_PATTERN.findall(text.casefold())


def detect_article_filter(question: str) -> str | None:
    if re.search(r"\barticles\s+(?:premier|\d+)", question, flags=re.IGNORECASE):
        return None
    references = re.findall(
        r"\b(?:article|art\.?)\s+(premier|\d+(?:\s+(?:bis|ter))?)\b",
        question,
        flags=re.IGNORECASE,
    )
    if len(references) != 1:
        return None
    reference = references[0].casefold()
    return "1" if reference == "premier" else re.sub(r"\s+", " ", reference)


class IndexStore:
    def __init__(
        self,
        index_dir: Path,
        embedding_model: str,
        embedding_device: str,
        reranker_model: str,
        min_dense_score: float,
        min_lexical_score: float,
        index_version: str,
        rerank_enabled: bool = False,
        embedding_base_url: str = "",
        embedding_api_key: str = "",
        embedding_api_model: str = "",
        embedding_timeout_seconds: float = 20,
        allow_local_embeddings: bool = True,
        dense_retrieval_enabled: bool = True,
    ):
        self.index_dir = index_dir
        self.embedding_model_name = embedding_model
        self.embedding_device = embedding_device
        self.reranker_model_name = reranker_model
        self.min_dense_score = min_dense_score
        self.min_lexical_score = min_lexical_score
        self.index_version = index_version
        self.rerank_enabled = rerank_enabled
        self.embedding_base_url = embedding_base_url
        self.embedding_api_key = embedding_api_key
        self.embedding_api_model = embedding_api_model or embedding_model
        self.embedding_timeout_seconds = embedding_timeout_seconds
        self.allow_local_embeddings = allow_local_embeddings
        self.dense_retrieval_enabled = dense_retrieval_enabled
        self.chunks: list[dict[str, Any]] = []
        self.manifest: dict[str, Any] = {}
        self.faiss_index = None
        self._embedding_model = None
        self._reranker = None
        self._load()

    def _load(self) -> None:
        chunks_path = self.index_dir / "chunks.jsonl"
        manifest_path = self.index_dir / "manifest.json"
        index_path = self.index_dir / "faiss.index"
        if not (chunks_path.is_file() and manifest_path.is_file() and index_path.is_file()):
            return

        import faiss

        self.chunks = [
            json.loads(line)
            for line in chunks_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.faiss_index = faiss.read_index(str(index_path))
        if self.manifest.get("index_version") != self.index_version:
            raise ValueError("La version d'index configurée ne correspond pas au manifeste.")
        if self.faiss_index.ntotal != len(self.chunks):
            raise ValueError(
                "L'index FAISS et chunks.jsonl ne contiennent pas le même nombre d'éléments."
            )
        if self.manifest.get("chunk_count") != len(self.chunks):
            raise ValueError(
                "Le manifeste et chunks.jsonl ne contiennent pas le même nombre d'éléments."
            )
        if self.manifest.get("embedding_dimension") != self.faiss_index.d:
            raise ValueError("La dimension FAISS ne correspond pas au manifeste.")
        if self.manifest.get("embedding_model") != self.embedding_model_name:
            raise ValueError("Le modèle d'embedding configuré ne correspond pas à l'index.")
        if any(
            chunk.get("embedding_model") != self.manifest.get("embedding_model")
            for chunk in self.chunks
        ):
            raise ValueError("Le modèle d'embedding des chunks ne correspond pas au manifeste.")
        source_hash = self.manifest.get("source_sha256")
        chunk_ids = [chunk.get("chunk_id") for chunk in self.chunks]
        if not source_hash or any(
            chunk.get("source_sha256") != source_hash for chunk in self.chunks
        ):
            raise ValueError("Le hash source des chunks ne correspond pas au manifeste.")
        if any(not chunk_id for chunk_id in chunk_ids) or len(set(chunk_ids)) != len(chunk_ids):
            raise ValueError("Les identifiants de chunks sont absents ou dupliqués.")
        required_fields = {"article_number", "article_label", "text", "page_start", "page_end"}
        if any(not required_fields.issubset(chunk) for chunk in self.chunks):
            raise ValueError("Un ou plusieurs chunks ne contiennent pas les métadonnées requises.")

    @property
    def loaded(self) -> bool:
        return bool(self.chunks and self.faiss_index is not None)

    @property
    def article_numbers(self) -> set[str]:
        return {chunk["article_number"] for chunk in self.chunks}

    def get_embedding_model(self):
        if self._embedding_model is None:
            if self.embedding_base_url:
                if self.faiss_index is None:
                    raise RuntimeError("Index documentaire indisponible.")
                self._embedding_model = OpenAICompatibleEmbeddingClient(
                    base_url=self.embedding_base_url,
                    api_key=self.embedding_api_key,
                    model=self.embedding_api_model,
                    timeout=self.embedding_timeout_seconds,
                    expected_dimension=self.faiss_index.d,
                )
                return self._embedding_model
            if not self.allow_local_embeddings:
                raise RuntimeError(
                    "Un service d'embedding distant est obligatoire dans cet environnement."
                )
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as error:
                raise RuntimeError(
                    "La recherche dense nécessite l'extra `embeddings` "
                    "et PyTorch installé en version CPU."
                ) from error

            self._embedding_model = SentenceTransformer(
                self.embedding_model_name, device=self.embedding_device
            )
        return self._embedding_model

    def retrieve(
        self,
        question: str,
        article_filter: str | None = None,
        dense_top_k: int = 20,
        bm25_top_k: int = 20,
        fusion_top_k: int = 30,
        rerank_top_k: int = 5,
    ) -> list[dict[str, Any]]:
        if not self.loaded:
            raise RuntimeError("Index documentaire indisponible.")

        candidate_indices: dict[int, float] = defaultdict(float)
        filtered = [
            index
            for index, chunk in enumerate(self.chunks)
            if article_filter is None or chunk["article_number"] == article_filter
        ]
        if not filtered:
            return []

        if self.dense_retrieval_enabled:
            query_vector = np.asarray(
                self.get_embedding_model().encode(
                    [f"query: {question}"], convert_to_numpy=True, normalize_embeddings=True
                ),
                dtype=np.float32,
            )
            dense_scores, dense_indices = self.faiss_index.search(
                query_vector, self.faiss_index.ntotal
            )
            dense_rank = 0
            for rank, index in enumerate(dense_indices[0], start=1):
                if (
                    index >= 0
                    and index in filtered
                    and float(dense_scores[0][rank - 1]) >= self.min_dense_score
                ):
                    dense_rank += 1
                    if dense_rank > dense_top_k:
                        break
                    candidate_indices[int(index)] += 1 / (60 + rank)

        query_tokens = tokenize(question)
        document_tokens = [tokenize(self.chunks[index]["text"]) for index in filtered]
        document_frequency: Counter[str] = Counter()
        for tokens in document_tokens:
            document_frequency.update(set(tokens))
        average_length = sum(map(len, document_tokens)) / max(1, len(document_tokens))
        lexical_scores: list[tuple[int, float]] = []
        for index, tokens in zip(filtered, document_tokens):
            frequencies = Counter(tokens)
            score = 0.0
            for term in query_tokens:
                frequency = frequencies[term]
                if not frequency:
                    continue
                inverse_frequency = (len(filtered) - document_frequency[term] + 0.5) / (
                    document_frequency[term] + 0.5
                )
                inverse_frequency = max(0.0, math.log1p(inverse_frequency))
                denominator = frequency + 1.5 * (
                    1 - 0.75 + 0.75 * len(tokens) / max(average_length, 1)
                )
                score += inverse_frequency * (frequency * 2.5 / denominator)
            if score >= self.min_lexical_score:
                lexical_scores.append((index, score))
        lexical_scores.sort(key=lambda pair: pair[1], reverse=True)
        for rank, (index, _) in enumerate(lexical_scores[:bm25_top_k], start=1):
            candidate_indices[index] += 1 / (60 + rank)

        ranked = sorted(candidate_indices, key=candidate_indices.get, reverse=True)[:fusion_top_k]
        candidates = [self.chunks[index] for index in ranked]
        return self._rerank(question, candidates)[:rerank_top_k]

    def _rerank(self, question: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.rerank_enabled or len(candidates) < 2:
            return candidates
        try:
            if self._reranker is None:
                try:
                    from sentence_transformers import CrossEncoder
                except ImportError as error:
                    raise RuntimeError("Le reclassement nécessite l'extra `embeddings`.") from error

                self._reranker = CrossEncoder(self.reranker_model_name)
            scores = self._reranker.predict(
                [(question, candidate["text"]) for candidate in candidates]
            )
            return [
                candidate
                for _, candidate in sorted(
                    zip(scores, candidates), key=lambda pair: float(pair[0]), reverse=True
                )
            ]
        except (OSError, RuntimeError, ValueError) as error:
            raise RuntimeError("Le reranker n'est pas disponible.") from error

    def articles(self, article_number: str) -> list[dict[str, Any]]:
        return [chunk for chunk in self.chunks if chunk["article_number"] == article_number]
