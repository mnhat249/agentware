"""Optional local embeddings for dedup layer 4 (``pip install agentware[embed]``).

Without fastembed installed, :func:`load_embedder` returns None and dedup uses layers 1–3.
The model (``BAAI/bge-small-en-v1.5``, ~67 MB) downloads on first use.
"""

from __future__ import annotations

import math
from typing import Protocol

MODEL_NAME = "BAAI/bge-small-en-v1.5"


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedder:
    def __init__(self, model_name: str = MODEL_NAME) -> None:
        from fastembed import TextEmbedding  # type: ignore[import-not-found]

        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, vector)) for vector in self._model.embed(texts)]


def load_embedder() -> Embedder | None:
    try:
        return FastEmbedder()
    except ImportError:
        return None
    except Exception:  # model download failed, offline, etc.: run without layer 4
        return None


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def mean(vectors: list[list[float]]) -> list[float]:
    n = len(vectors)
    return [sum(column) / n for column in zip(*vectors, strict=True)]
