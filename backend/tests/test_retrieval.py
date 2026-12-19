from app.retrieval import IndexStore


def test_lexical_only_retrieval_does_not_load_embeddings(tmp_path):
    store = IndexStore(
        tmp_path,
        "model",
        "cpu",
        "reranker",
        0.35,
        0.1,
        "v1",
        allow_local_embeddings=False,
        dense_retrieval_enabled=False,
    )
    store.chunks = [
        {
            "chunk_id": "chunk-178",
            "article_number": "178",
            "article_label": "Article 178",
            "text": "Les journalistes doivent protéger les sources journalistiques.",
            "page_start": 46,
            "page_end": 47,
        }
    ]
    store.faiss_index = object()

    passages = store.retrieve("protéger les sources journalistiques")

    assert [passage["article_number"] for passage in passages] == ["178"]
    assert store._embedding_model is None
