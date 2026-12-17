from __future__ import annotations

from app.core.config import settings
from app.services.rag.embeddings import EmbeddingService

VOCAB = [
    "retention", "payment", "concrete", "curing", "safety", "helmet",
    "penalty", "delay", "warranty", "defect", "insurance", "scaffold",
]

STUB_MODEL = "stub-embed"


def dimensions() -> int:
    return settings.RAG_EMBEDDING_DIMENSIONS


def vector_for(text: str) -> list[float]:
    lowered = text.lower()
    counts = [float(lowered.count(word)) for word in VOCAB]
    counts.append(1.0)
    return counts + [0.0] * max(0, dimensions() - len(counts))


class _Item:
    def __init__(self, index: int, embedding: list[float]):
        self.index = index
        self.embedding = embedding


class _Usage:
    def __init__(self, total: int):
        self.total_tokens = total


class _Response:
    def __init__(self, data: list[_Item]):
        self.data = data
        self.usage = _Usage(10 * len(data))


class StubEmbeddingClient:
    VOCAB = VOCAB

    def __init__(self):
        self.embeddings = self
        self.calls = 0

    def create(self, model, input):  # noqa: A002 - the OpenAI kwarg is named `input`
        self.calls += 1
        return _Response([_Item(i, vector_for(item)) for i, item in enumerate(input)])


def stub_embedding_service(client: StubEmbeddingClient | None = None) -> EmbeddingService:
    return EmbeddingService(client=client or StubEmbeddingClient(), model=STUB_MODEL)


def zero_vector() -> list[float]:
    return [0.0] * dimensions()
