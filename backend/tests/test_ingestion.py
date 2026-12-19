import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import fitz
import pytest

from app.ingestion import _normalize_label, _split_long_article, parse_pdf
from app.retrieval import IndexStore, detect_article_filter


def test_normalize_article_labels():
    assert _normalize_label("premier") == "1"
    assert _normalize_label("12 bis") == "12 bis"


def test_article_filter_only_narrows_single_explicit_reference():
    assert detect_article_filter("Que prévoit l'article 12 bis ?") == "12 bis"
    assert detect_article_filter("Que prévoit l'article premier ?") == "1"
    assert detect_article_filter("Compare les articles 12 et article 15.") is None


def test_long_article_chunks_keep_overlap_and_order():
    text = " ".join(f"mot{i}" for i in range(700))
    chunks = _split_long_article(text, max_words=400, overlap=50)
    assert len(chunks) == 2
    first_words = chunks[0].split()
    second_words = chunks[1].split()
    assert first_words[-50:] == second_words[:50]
    assert second_words[-1] == "mot699"


def test_parse_pdf_finds_articles_and_source_pages(tmp_path: Path):
    pdf_path = tmp_path / "source.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "TITRE PREMIER.- DISPOSITIONS GENERALES\n"
        "Article premier.- Le journaliste a des droits.\n"
        "Article 2.- La presse est libre.",
    )
    document.save(pdf_path)
    document.close()

    chunks, report = parse_pdf(pdf_path)

    assert [chunk["article_number"] for chunk in chunks] == ["1", "2"]
    assert all(chunk["page_start"] == chunk["page_end"] == 1 for chunk in chunks)
    assert report["article_count"] == 2
    assert report["missing_article_numbers"] == []


def test_structure_headings_are_metadata_not_previous_article_text(tmp_path: Path):
    pdf_path = tmp_path / "structured.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Article premier.- La presse est libre.\n"
        "TITRE II.- DISPOSITIONS SPECIFIQUES\n"
        "Chapitre premier.- Entreprises de presse\n"
        "Section première.- Publications nationales\n"
        "Article 2.- Le journal est enregistré.",
    )
    document.save(pdf_path)
    document.close()

    chunks, _ = parse_pdf(pdf_path)

    assert "TITRE II" not in chunks[0]["text"]
    assert chunks[1]["title"].startswith("TITRE II")
    assert chunks[1]["chapter"].startswith("Chapitre premier")
    assert chunks[1]["section"].startswith("Section première")


def test_index_loader_rejects_chunks_from_a_different_source(tmp_path: Path, monkeypatch):
    chunk = {
        "chunk_id": "chunk-1",
        "source_sha256": "different",
        "article_number": "1",
        "article_label": "Article premier",
        "text": "Article premier.- Texte.",
        "page_start": 1,
        "page_end": 1,
        "embedding_model": "model",
    }
    manifest = {
        "chunk_count": 1,
        "index_version": "v1",
        "embedding_dimension": 2,
        "embedding_model": "model",
        "source_sha256": "expected",
    }
    (tmp_path / "chunks.jsonl").write_text(json.dumps(chunk), encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "faiss.index").touch()
    fake_faiss = ModuleType("faiss")
    fake_faiss.read_index = lambda _: SimpleNamespace(ntotal=1, d=2)
    monkeypatch.setitem(sys.modules, "faiss", fake_faiss)

    with pytest.raises(ValueError, match="hash source"):
        IndexStore(tmp_path, "model", "cpu", "reranker", 0.35, 1.0, "v1")


def test_cpu_retrieval_skips_cross_encoder_by_default(tmp_path: Path):
    store = IndexStore(tmp_path, "model", "cpu", "reranker", 0.35, 1.0, "v1")
    candidates = [{"chunk_id": "first"}, {"chunk_id": "second"}]

    assert store._rerank("question", candidates) is candidates
    assert store._reranker is None
