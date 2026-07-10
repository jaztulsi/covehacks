"""Embedding interface + implementations. Production: Gemini; dev/tests: deterministic hashing."""

import hashlib
import math
import re
from typing import Protocol

from google import genai
from google.genai import types

EMBEDDING_DIM = 768


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class GeminiEmbedder:
    """Semantic embeddings via the Gemini embedding model (same 768-dim space as §9)."""

    def __init__(
        self,
        client: genai.Client,
        *,
        model: str = "gemini-embedding-001",
        dim: int = EMBEDDING_DIM,
    ) -> None:
        self._client = client
        self._model = model
        self._dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        result = await self._client.aio.models.embed_content(
            model=self._model,
            contents=texts,
            config=types.EmbedContentConfig(
                output_dimensionality=self._dim, task_type="SEMANTIC_SIMILARITY"
            ),
        )
        return [list(embedding.values or []) for embedding in result.embeddings or []]


class HashingEmbedder:
    """Deterministic bag-of-words feature hashing into the same 768-dim space.

    # ponytail: mock embeddings — matches on token overlap only, no real semantics.
    # GeminiEmbedder is the production path; this keeps dev and tests offline.
    """

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self._dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self._dim
        for token in re.findall(r"[a-z']+", text.lower()):
            token = token.rstrip("s") or token  # crude plural fold: "pills" ~ "pill"
            digest = int(hashlib.md5(token.encode(), usedforsecurity=False).hexdigest(), 16)
            # signed feature hashing: collisions cancel in expectation
            vector[digest % self._dim] += 1.0 if (digest >> 16) % 2 == 0 else -1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector
