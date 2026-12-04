"""Choosing which labelled examples a call gets to see.

This is what draws #20's curve. The question there is not "how accurate is
the model" but "how many labels buy how much accuracy, and where does
labelling stop paying" -- so the number of examples is a dial, and how they
are picked is a strategy.

`knn` uses `embeddinggemma-300M`, which is already resident on pharos, so
retrieval costs no new infrastructure. Selection is always leave-one-out: a
case never retrieves itself, which would turn the curve into a lookup table.
"""

from __future__ import annotations

import random
from typing import Any, Sequence

import httpx

from .cases import Case

STRATEGIES = ("none", "random", "knn")


class Embedder:
    """llama-server's `/v1/embeddings`, with a tiny in-process cache."""

    def __init__(self, base_url: str, model: str = "embeddinggemma-300M-Q8_0", timeout: float = 60.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.http = httpx.Client(timeout=timeout)
        self._cache: dict[str, list[float]] = {}

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if t not in self._cache]
        if missing:
            r = self.http.post(
                f"{self.base_url}/v1/embeddings",
                json={"model": self.model, "input": missing},
            )
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d.get("index", 0))
            for t, d in zip(missing, data):
                self._cache[t] = [float(x) for x in d["embedding"]]
        return [self._cache[t] for t in texts]

    def close(self) -> None:
        self.http.close()


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def select(
    case: Case,
    pool: Sequence[Case],
    k: int,
    *,
    strategy: str = "knn",
    embedder: Embedder | None = None,
    seed: int = 0,
) -> list[Case]:
    if k <= 0 or strategy == "none":
        return []
    others = [c for c in pool if c.id != case.id]
    if not others:
        return []
    if strategy == "random":
        return random.Random(f"{seed}:{case.id}").sample(others, min(k, len(others)))
    if strategy != "knn":
        raise ValueError(f"unknown shot strategy {strategy!r}; have {list(STRATEGIES)}")
    if embedder is None:
        raise ValueError("knn needs an embedder")
    vecs = embedder.embed([case.text] + [c.text for c in others])
    query, rest = vecs[0], vecs[1:]
    ranked = sorted(zip(others, rest), key=lambda pair: _cosine(query, pair[1]), reverse=True)
    # Nearest last, so the most relevant example sits closest to the question.
    return [c for c, _ in ranked[:k]][::-1]


def as_messages(examples: Sequence[Case], task: str) -> list[dict[str, Any]]:
    """Examples as prior turns, which is the shape every chat backend takes."""
    import json

    from .cases import flatten_extract  # noqa: F401  (kept for symmetry)

    out: list[dict[str, Any]] = []
    for ex in examples:
        if task == "route":
            answer = json.dumps({"intent": ex.intent}, ensure_ascii=False)
        else:
            answer = json.dumps(ex.extract or {}, ensure_ascii=False)
        out.append({"role": "user", "content": ex.text})
        out.append({"role": "assistant", "content": answer})
    return out
