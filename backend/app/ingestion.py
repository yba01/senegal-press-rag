import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf as fitz

SOURCE_TITLE = "Code de la Presse du Sénégal"
ARTICLE_PATTERN = re.compile(
    r"(?im)^[ \t]*Article[ \t]+(premier|\d+(?:[ \t]+(?:bis|ter))?)[ \t]*[-.]"
)
STRUCTURE_PATTERN = re.compile(
    r"(?im)^[ \t\f]*(?P<kind>LIVRE|TITRE|CHAPITRE|SECTION|PARAGRAPHE)[ \t]+[^\r\n]+"
)
WORD_PATTERN = re.compile(r"\S+")


def _normalize_label(label: str) -> str:
    if label.casefold() == "premier":
        return "1"
    return re.sub(r"\s+", " ", label.strip()).casefold()


def _page_at(offset: int, page_offsets: list[tuple[int, int]]) -> int | None:
    for start, end in page_offsets:
        if start <= offset < end:
            return page_offsets.index((start, end)) + 1
    return None


def _split_long_article(text: str, max_words: int = 650, overlap: int = 80) -> list[str]:
    words = WORD_PATTERN.findall(text)
    if len(words) <= max_words:
        return [text.strip()]
    parts = []
    start = 0
    while start < len(words):
        end = min(start + max_words, len(words))
        parts.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = end - overlap
    return parts


def parse_pdf(pdf_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF source introuvable : {pdf_path}")

    raw_hash = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    page_offsets: list[tuple[int, int]] = []
    page_texts: list[str] = []
    with fitz.open(pdf_path) as document:
        for page in document:
            page_texts.append(page.get_text("text"))
        page_count = len(document)

    if not any(text.strip() for text in page_texts):
        raise ValueError("Aucun texte extractible : ce PDF nécessite un OCR avant ingestion.")

    combined_parts = []
    cursor = 0
    for text in page_texts:
        combined_parts.append(text)
        page_offsets.append((cursor, cursor + len(text)))
        cursor += len(text) + 1
    combined = "\n".join(combined_parts)

    matches = list(ARTICLE_PATTERN.finditer(combined))
    if not matches:
        raise ValueError("Aucun article détecté dans le PDF ; ingestion interrompue.")
    structure_matches = list(STRUCTURE_PATTERN.finditer(combined))

    sha = raw_hash
    chunks: list[dict[str, Any]] = []
    article_labels: list[str] = []
    for match_index, match in enumerate(matches):
        raw_label = re.sub(r"\s+", " ", match.group(1).strip())
        article_number = _normalize_label(raw_label)
        article_label = f"Article {raw_label}"
        article_labels.append(article_number)
        end = matches[match_index + 1].start() if match_index + 1 < len(matches) else len(combined)
        trailing_headings = [
            heading.start() for heading in structure_matches if match.end() <= heading.start() < end
        ]
        article_end = min(trailing_headings, default=end)
        article_text = re.sub(r"\s+", " ", combined[match.start() : article_end]).strip()
        passages = _split_long_article(article_text)
        page_start = _page_at(match.start(), page_offsets)
        page_end = _page_at(max(match.start(), article_end - 1), page_offsets)
        hierarchy: dict[str, str] = {}
        for heading in structure_matches:
            if heading.end() > match.start():
                break
            kind = heading.group("kind").upper()
            hierarchy[kind] = re.sub(r"\s+", " ", heading.group()).strip()
            descendants = {
                "LIVRE": ("TITRE", "CHAPITRE", "SECTION", "PARAGRAPHE"),
                "TITRE": ("CHAPITRE", "SECTION", "PARAGRAPHE"),
                "CHAPITRE": ("SECTION", "PARAGRAPHE"),
                "SECTION": ("PARAGRAPHE",),
                "PARAGRAPHE": (),
            }
            for descendant in descendants[kind]:
                hierarchy.pop(descendant, None)
        paragraph_heading = hierarchy.get("PARAGRAPHE")
        paragraph_match = (
            re.search(r"\b(premier|première|\d+)\b", paragraph_heading, flags=re.IGNORECASE)
            if paragraph_heading
            else None
        )
        context_parts = [
            SOURCE_TITLE,
            *(
                hierarchy[key]
                for key in ("LIVRE", "TITRE", "CHAPITRE", "SECTION", "PARAGRAPHE")
                if key in hierarchy
            ),
            article_label,
        ]
        for part_index, passage in enumerate(passages, start=1):
            context = " > ".join(context_parts)
            chunks.append(
                {
                    "chunk_id": f"cp-senegal-v1-art-{article_number}-part-{part_index:02d}",
                    "source_id": "code_presse_senegal",
                    "source_title": SOURCE_TITLE,
                    "source_file": pdf_path.name,
                    "source_sha256": sha,
                    "source_version": "Loi n° 2017-27 du 13 juillet 2017",
                    "page_start": page_start,
                    "page_end": page_end,
                    "article_number": article_number,
                    "article_label": article_label,
                    "book": hierarchy.get("LIVRE"),
                    "title": hierarchy.get("TITRE"),
                    "chapter": hierarchy.get("CHAPITRE"),
                    "section": hierarchy.get("SECTION"),
                    "paragraph_number": paragraph_match.group(1) if paragraph_match else None,
                    "chunk_index": part_index,
                    "chunk_count_for_article": len(passages),
                    "text": passage,
                    "embedding_model": "intfloat/multilingual-e5-base",
                    "ingestion_version": "1.0.0",
                    "embedding_text": f"passage: {context}\n{passage}",
                }
            )

    distinct = set(article_labels)
    numbered = sorted(int(item.split()[0]) for item in distinct if item.split()[0].isdigit())
    missing = [
        number for number in range(1, max(numbered, default=0) + 1) if str(number) not in distinct
    ]
    duplicates = sorted({item for item in article_labels if article_labels.count(item) > 1})
    first_page = page_texts[0] if page_texts else ""
    report = {
        "source_file": pdf_path.name,
        "source_sha256": sha,
        "source_version": "Loi n° 2017-27 du 13 juillet 2017",
        "page_count": page_count,
        "article_count": len(distinct),
        "article_occurrences": len(article_labels),
        "chunk_count": len(chunks),
        "missing_article_numbers": missing,
        "duplicate_article_numbers": duplicates,
        "text_characters": sum(len(text) for text in page_texts),
        "first_page_text_characters": len(first_page.strip()),
    }
    return chunks, report


def write_artifacts(
    pdf_path: Path,
    output_dir: Path,
    embedding_model: str,
    embedding_device: str,
    embedding_batch_size: int = 16,
    index_version: str = "v1",
) -> dict[str, Any]:
    try:
        import faiss
        import numpy as np
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise RuntimeError(
            "L'indexation nécessite les dépendances d'embedding. "
            "Installez d'abord PyTorch CPU, puis `pip install -e '.[embeddings]'`."
        ) from error

    chunks, report = parse_pdf(pdf_path)
    for chunk in chunks:
        chunk["embedding_model"] = embedding_model
    model = SentenceTransformer(embedding_model, device=embedding_device)
    vectors = model.encode(
        [chunk["embedding_text"] for chunk in chunks],
        batch_size=embedding_batch_size,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True,
    )
    vectors = np.asarray(vectors, dtype="float32")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)

    output_dir.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(output_dir / "faiss.index"))
    with (output_dir / "chunks.jsonl").open("w", encoding="utf-8") as file:
        for chunk in chunks:
            file.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    manifest = {
        **report,
        "index_version": index_version,
        "index_type": "IndexFlatIP",
        "embedding_model": embedding_model,
        "embedding_dimension": int(vectors.shape[1]),
        "ingestion_version": "1.0.0",
        "ingestion_date": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "ingestion_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
