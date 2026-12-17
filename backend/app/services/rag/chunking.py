from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from app.core.config import settings
from app.services.rag.pdf_text import PageText


@dataclass(frozen=True)
class Chunk:
    page_number: int
    chunk_index: int
    content: str
    token_count: int


@lru_cache(maxsize=4)
def _encoder(model: str):
    try:
        import tiktoken
    except ImportError:  # pragma: no cover - only in a build without tiktoken
        return None
    try:
        return tiktoken.encoding_for_model(model)
    except Exception:
        try:
            return tiktoken.get_encoding("cl100k_base")
        except Exception:
            return None


def count_tokens(text: str, model: str | None = None) -> int:
    encoder = _encoder(model or settings.OPENAI_EMBEDDING_MODEL)
    if encoder is None:
        return max(1, int(len(text.split()) * 1.3))
    return len(encoder.encode(text))


def _split_tokens(text: str, model: str) -> tuple[list, object | None]:
    encoder = _encoder(model)
    if encoder is None:
        return text.split(), None
    return encoder.encode(text), encoder


def _join_tokens(pieces: list, encoder: object | None) -> str:
    if encoder is None:
        return " ".join(pieces)
    return encoder.decode(pieces)


def chunk_page(
    page: PageText,
    *,
    start_index: int,
    max_tokens: int | None = None,
    overlap: int | None = None,
    model: str | None = None,
) -> list[Chunk]:
    max_tokens = max_tokens or settings.RAG_CHUNK_TOKENS
    overlap = settings.RAG_CHUNK_OVERLAP if overlap is None else overlap
    model = model or settings.OPENAI_EMBEDDING_MODEL

    if overlap >= max_tokens:
        overlap = max_tokens // 4

    tokens, encoder = _split_tokens(page.text, model)
    if not tokens:
        return []

    chunks: list[Chunk] = []
    step = max_tokens - overlap
    position = 0
    index = start_index

    while position < len(tokens):
        window = tokens[position : position + max_tokens]
        content = _join_tokens(window, encoder).strip()
        if content:
            chunks.append(
                Chunk(
                    page_number=page.page_number,
                    chunk_index=index,
                    content=content,
                    token_count=len(window),
                )
            )
            index += 1
        if position + max_tokens >= len(tokens):
            break
        position += step

    return chunks


def chunk_pages(
    pages: list[PageText],
    *,
    max_tokens: int | None = None,
    overlap: int | None = None,
    model: str | None = None,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        chunks.extend(
            chunk_page(
                page,
                start_index=len(chunks),
                max_tokens=max_tokens,
                overlap=overlap,
                model=model,
            )
        )
    return chunks
