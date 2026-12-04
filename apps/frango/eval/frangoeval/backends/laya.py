"""A decision model reached through its Python SDK.

The one backend that is not HTTP, and the single reason this harness is
Python rather than Go. It returns a typed choice and a probability in one
forward pass and generates no text -- so it is also the only backend that can
be scored for calibration, which the router needs before it can threshold on
confidence.

Optional: `uv sync --extra laya`. Absent, it reports why rather than crashing
the run.
"""

from __future__ import annotations

import time
from typing import Any

from ..schemas import INTENTS
from .base import Call, Response


class LayaDecision:
    def __init__(
        self,
        name: str,
        model: str,
        *,
        labels: tuple[str, ...] = INTENTS,
        device: str | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.labels = tuple(labels)
        self.device = device
        self._client: Any = None
        self._error: str | None = None

    def supports(self, call: Call) -> bool:
        # Classification only: a decision model has no extraction to give.
        return call.task == "route" and call.audio is None and call.text is not None

    def provenance(self) -> dict[str, Any]:
        return {
            "backend": self.name,
            "kind": "python-sdk:laya",
            "endpoint": None,
            "model": self.model,
            "quant": None,
            "build": self._sdk_version(),
            "labels": list(self.labels),
        }

    def _sdk_version(self) -> str | None:
        try:
            import laya  # type: ignore

            return f"laya {getattr(laya, '__version__', 'unknown')}"
        except Exception:
            return None

    def _ensure(self) -> Any:
        if self._client is None and self._error is None:
            try:
                import laya  # type: ignore

                kw = {"device": self.device} if self.device else {}
                self._client = laya.Laya(self.model, **kw)
            except Exception as exc:  # noqa: BLE001
                self._error = f"laya unavailable: {type(exc).__name__}: {exc}"
        return self._client

    def run(self, call: Call) -> Response:
        client = self._ensure()
        if client is None:
            return Response(parsed=None, valid=False, latency_ms=0.0, error=self._error)
        started = time.perf_counter()
        try:
            out = client.choice(call.text or "", list(self.labels))
        except Exception as exc:  # noqa: BLE001
            return Response(
                parsed=None,
                valid=False,
                latency_ms=(time.perf_counter() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            )
        latency = (time.perf_counter() - started) * 1000
        label, probs = _read(out, self.labels)
        if label is None:
            return Response(
                parsed=None, valid=False, latency_ms=latency, raw=repr(out)[:800],
                error="could not read a label off the SDK response",
            )
        return Response(
            parsed={"intent": label},
            valid=True,
            latency_ms=latency,
            probabilities=probs,
            # Local and resident once constructed; the first call pays the
            # load, so the runner's warm-up call keeps it out of the p50.
            cold=False,
            raw=repr(out)[:800],
        )

    def close(self) -> None:
        self._client = None


def _read(out: Any, labels: tuple[str, ...]) -> tuple[str | None, dict[str, float] | None]:
    """Read a label and a distribution off whatever shape the SDK returns.

    The SDK's exact response shape is unverified here -- #20 is where it gets
    pinned down against the real package. Until then this reads the shapes it
    plausibly takes and says so loudly when none of them fit, rather than
    silently scoring a guess.
    """
    probs: dict[str, float] | None = None
    for attr in ("probabilities", "scores", "probs"):
        v = getattr(out, attr, None) or (out.get(attr) if isinstance(out, dict) else None)
        if isinstance(v, dict) and v:
            probs = {str(k): float(x) for k, x in v.items()}
            break
        if isinstance(v, (list, tuple)) and len(v) == len(labels):
            probs = {labels[i]: float(x) for i, x in enumerate(v)}
            break
    for attr in ("label", "choice", "answer", "value"):
        v = getattr(out, attr, None) or (out.get(attr) if isinstance(out, dict) else None)
        if isinstance(v, str) and v in labels:
            return v, probs
    if isinstance(out, str) and out in labels:
        return out, probs
    if probs:
        return max(probs, key=probs.__getitem__), probs
    return None, probs
