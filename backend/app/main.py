from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.providers import GuardClient, MuseClient, ProviderError
from app.retrieval import IndexStore, detect_article_filter
from app.schemas import (
    ArticleReference,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    Quote,
    SourceArticle,
)

settings = get_settings()
store = IndexStore(
    settings.index_dir,
    settings.embedding_model,
    settings.embedding_device,
    settings.reranker_model,
    settings.min_dense_score,
    settings.min_lexical_score,
    settings.index_version,
    settings.rerank_enabled,
    settings.embedding_base_url,
    settings.embedding_api_key,
    settings.embedding_api_model,
    settings.embedding_timeout_seconds,
    settings.app_env != "production",
    settings.dense_retrieval_enabled,
)
guard = GuardClient(
    settings.guard_base_url,
    settings.guard_api_key,
    settings.guard_model,
    settings.guard_timeout_seconds,
)
muse = MuseClient(
    settings.muse_base_url,
    settings.muse_api_key,
    settings.muse_model,
    settings.muse_timeout_seconds,
    settings.muse_max_tokens,
)
rate_lock = Lock()
request_times: dict[str, deque[float]] = defaultdict(deque)

app = FastAPI(title="Code de la Presse du Sénégal — RAG", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def _rate_limit(request: Request) -> None:
    identity = request.client.host if request.client else "unknown"
    now = monotonic()
    with rate_lock:
        history = request_times[identity]
        while history and now - history[0] >= 60:
            history.popleft()
        if len(history) >= settings.rate_limit_per_minute:
            raise HTTPException(status_code=429, detail="Limite de requêtes atteinte.")
        history.append(now)


def _source_article(chunks: list[dict]) -> SourceArticle:
    first = chunks[0]
    pages = sorted(
        {
            page
            for chunk in chunks
            for page in (chunk.get("page_start"), chunk.get("page_end"))
            if isinstance(page, int)
        }
    )
    return SourceArticle(
        article_number=first["article_number"],
        article_label=first["article_label"],
        pages=pages,
        quotes=[Quote(chunk_id=chunk["chunk_id"], text=chunk["text"]) for chunk in chunks],
    )


def _article_reference(chunks: list[dict]) -> ArticleReference:
    first = chunks[0]
    pages = sorted(
        {
            page
            for chunk in chunks
            for page in (chunk.get("page_start"), chunk.get("page_end"))
            if isinstance(page, int)
        }
    )
    return ArticleReference(
        article_number=first["article_number"],
        article_label=first["article_label"],
        pages=pages,
    )


def _format_citation(article: ArticleReference) -> str:
    pages = ", ".join(str(page) for page in article.pages)
    reference = article.article_label
    return f"{reference}, p. {pages}" if pages else reference


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        index_loaded=store.loaded,
        index_version=settings.index_version,
    )


@app.get(f"{settings.api_prefix}/health/ready")
def ready() -> dict[str, str]:
    if not store.loaded:
        raise HTTPException(status_code=503, detail="Index documentaire indisponible.")
    required_services = (
        settings.guard_base_url,
        settings.guard_api_key,
        settings.guard_model,
        settings.muse_base_url,
        settings.muse_api_key,
        settings.muse_model,
    )
    if settings.app_env == "production" and settings.dense_retrieval_enabled:
        required_services += (settings.embedding_base_url, settings.embedding_api_model)
    if not all(required_services):
        raise HTTPException(
            status_code=503, detail="Les services de modération et de génération sont requis."
        )
    return {"status": "ready"}


@app.get(f"{settings.api_prefix}/sources")
def sources() -> dict:
    return {
        "source_title": "Code de la Presse du Sénégal",
        "source_version": store.manifest.get("source_version"),
        "source_file_name": store.manifest.get("source_file"),
        "ingestion_date": store.manifest.get("ingestion_date"),
        "index_version": settings.index_version,
        "articles_indexed": len(store.article_numbers),
    }


@app.get(f"{settings.api_prefix}/articles/{{article_number}}")
def article(article_number: str) -> dict:
    chunks = store.articles(article_number)
    if not chunks:
        raise HTTPException(status_code=404, detail="Article absent du corpus indexé.")
    return {"article": _source_article(chunks)}


@app.post(f"{settings.api_prefix}/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    _rate_limit(request)
    request_id = str(uuid4())
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="La question ne peut pas être vide.")
    if len(question) > settings.max_question_chars:
        raise HTTPException(status_code=413, detail="La question dépasse la longueur maximale.")
    if not store.loaded:
        raise HTTPException(status_code=503, detail="Index documentaire indisponible.")
    if payload.article_filter and payload.article_filter not in store.article_numbers:
        raise HTTPException(
            status_code=422, detail="Le filtre désigne un article absent du corpus."
        )

    try:
        if not await guard.is_safe(question):
            return ChatResponse(
                status="refused",
                answer="Je ne peux pas traiter cette demande. Posez une question portant sur le Code de la Presse du Sénégal.",
                request_id=request_id,
                index_version=settings.index_version,
            )
        article_filter = payload.article_filter or detect_article_filter(question)
        passages = store.retrieve(
            question,
            article_filter=article_filter,
            dense_top_k=settings.dense_top_k,
            bm25_top_k=settings.bm25_top_k,
            fusion_top_k=settings.fusion_top_k,
            rerank_top_k=settings.rerank_top_k,
        )
        if not passages:
            return ChatResponse(
                status="insufficient_evidence",
                answer="Je ne trouve pas dans les passages du Code indexés de fondement suffisamment fiable pour répondre à cette question.",
                articles=[],
                request_id=request_id,
                index_version=settings.index_version,
            )
        answer = await muse.answer(question, passages)

        by_article: dict[str, list[dict]] = defaultdict(list)
        for passage in passages:
            by_article[passage["article_number"]].append(passage)
        article_references = [_article_reference(chunks) for chunks in by_article.values()]
        citation_text = " ; ".join(_format_citation(article) for article in article_references)
        answer_with_citations = f"{answer}\n\nRéférences : {citation_text}."

        if not await guard.is_safe(answer_with_citations):
            return ChatResponse(
                status="refused",
                answer="La réponse n'a pas pu être affichée après le contrôle de sécurité.",
                request_id=request_id,
                index_version=settings.index_version,
            )
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=503, detail="Le service documentaire est indisponible."
        ) from error

    return ChatResponse(
        status="answered",
        answer=answer_with_citations,
        articles=article_references,
        request_id=request_id,
        index_version=settings.index_version,
    )
