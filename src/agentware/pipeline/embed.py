"""Optional local embeddings for dedup layer 4 (``pip install agentware[embed]``).

Without fastembed installed, :func:`load_embedder` returns None and dedup uses layers 1–3.
A run never downloads the model (``BAAI/bge-small-en-v1.5``, ~67 MB): it is only used when
it is already in the local model cache (``<data dir>/models``). Fetch it once with
``agentware embed --download`` (:func:`download_model`).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Protocol

from agentware import paths
from agentware.trace.writer import TraceSink

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DOWNLOAD_HINT = "run `agentware embed --download`"


def model_cache_dir() -> Path:
    """Where the model lives. Not fastembed's default (a temp folder Windows may clear)."""
    return paths.data_dir() / "models"


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedder:
    def __init__(
        self,
        model_name: str = MODEL_NAME,
        *,
        local_files_only: bool = True,
        cache_dir: Path | None = None,
    ) -> None:
        from fastembed import TextEmbedding  # type: ignore[import-not-found]

        # local_files_only (fastembed >= 0.4): fail instead of downloading when not cached.
        self._model = TextEmbedding(
            model_name=model_name,
            cache_dir=str(cache_dir or model_cache_dir()),
            local_files_only=local_files_only,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, vector)) for vector in self._model.embed(texts)]


def load_embedder(trace: TraceSink | None = None) -> Embedder | None:
    """The local embedder, or None (layers 1–3 only). Never downloads during a run."""
    try:
        return FastEmbedder()
    except ImportError:  # optional extra not installed: expected, not a warning
        return None
    except Exception as exc:  # model not cached, broken cache, etc.: run without layer 4
        if trace is not None:
            trace.emit(
                "dedupe",
                "warning",
                message=(
                    f"embedding model unavailable, dedup layer 4 off ({DOWNLOAD_HINT}): {exc}"
                ),
                error=type(exc).__name__,
            )
        return None


def download_model(model_name: str = MODEL_NAME, cache_dir: Path | None = None) -> Path:
    """Fetch the model into the local cache (an explicit, user-started step). Returns the
    cache folder. Raises ImportError without the ``[embed]`` extra."""
    target = cache_dir or model_cache_dir()
    target.mkdir(parents=True, exist_ok=True)
    FastEmbedder(model_name, local_files_only=False, cache_dir=target)
    return target


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def mean(vectors: list[list[float]]) -> list[float]:
    n = len(vectors)
    return [sum(column) / n for column in zip(*vectors, strict=True)]
