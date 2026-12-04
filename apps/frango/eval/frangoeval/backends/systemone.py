"""llama-server's `/v1/systemone`: typed decision models, no token generated.

Found the hard way. A decision model answers `/v1/chat/completions` with
**HTTP 501 — "This model is a decision model without text generation, use
/v1/systemone"**, so the whole class of candidates in #20 and #21 is
unreachable over the chat API. They are not chat models and never were.

This matters beyond plumbing. The endpoint returns a **probability over every
option plus a confidence**, in one forward pass:

    {"answers": {"intent": {"choice": "set_log",
                            "probabilities": {...},
                            "confidence": 0.81}}}

That is the calibration data #17 needs before it can threshold on confidence,
and the chat path could never produce it. Brier and ECE are only measurable
on this backend.

The same endpoint takes audio (`files`, aliased `audio`), which makes an
audio-in decision model one hop from voice note to typed intent — #19's third
shape, reachable without a second runtime.

Contract read off `tools/server/server-decision.{h,cpp}` and verified against
pharos on build b12977.
"""

from __future__ import annotations

import base64
import time
from typing import Any

from .. import audio as audio_mod
from .. import prompts
from ..schemas import INTENT_GLOSS, INTENTS
from .base import Call, Response
from .llama_server import LlamaServer

#: The question id asked of every decision model. One `choice` question.
QUESTION_ID = "intent"


class LlamaServerSystemOne(LlamaServer):
    """A typed decision model on pharos, asked one `choice` question."""

    mode = "systemone"

    def __init__(self, name: str, base_url: str, model: str, *, audio: bool = False, **kw: Any) -> None:
        super().__init__(name, base_url, model, **kw)
        #: Whether to send the case's voice note instead of its text.
        self.audio_in = audio

    def supports(self, call: Call) -> bool:
        # A decision model returns a typed choice, never a structured row, so
        # it answers routing and nothing else.
        if call.task != "route":
            return False
        return call.audio is not None if self.audio_in else call.text is not None

    def provenance(self) -> dict[str, Any]:
        p = super().provenance()
        p["kind"] = "llama-server:systemone" + (":audio" if self.audio_in else "")
        p["question_type"] = "choice"
        return p

    def _body(self, call: Call) -> dict[str, Any]:  # type: ignore[override]
        body: dict[str, Any] = {
            "model": self.model,
            "questions": {
                QUESTION_ID: {
                    "type": "choice",
                    "instructions": prompts.SYSTEMONE_INSTRUCTIONS,
                    # Option descriptions are the glossary's own words, so the
                    # same six labels mean the same thing on every backend.
                    "criteria": dict(INTENT_GLOSS),
                }
            },
        }
        if self.audio_in and call.audio is not None:
            prepared, self._convert_ms = audio_mod.prepare(call.audio)
            data = base64.b64encode(prepared.read_bytes()).decode()
            body["state"] = None
            body["audio"] = [f"data:audio/{prepared.suffix.lstrip('.') or 'wav'};base64,{data}"]
        else:
            body["state"] = call.text or ""
        return body

    def run(self, call: Call) -> Response:
        cold = self.is_loaded()
        cold = None if cold is None else (not cold)
        self._convert_ms = 0.0
        try:
            body = self._body(call)
        except audio_mod.ConversionError as exc:
            return Response(parsed=None, valid=False, latency_ms=0.0, cold=cold, error=str(exc))

        started = time.perf_counter()
        try:
            r = self.http.post(f"{self.base_url}/v1/systemone", json=body)
        except Exception as exc:  # noqa: BLE001
            return Response(
                parsed=None, valid=False,
                latency_ms=(time.perf_counter() - started) * 1000,
                cold=cold, error=f"{type(exc).__name__}: {exc}",
            )
        latency = (time.perf_counter() - started) * 1000
        if r.status_code != 200:
            return Response(
                parsed=None, valid=False, latency_ms=latency, cold=cold,
                raw=r.text[:800], error=f"HTTP {r.status_code}",
            )

        payload = r.json()
        usage = payload.get("usage") or {}
        extra: dict[str, Any] = {"served_model": payload.get("model")}
        if self._convert_ms:
            extra["convert_ms"] = round(self._convert_ms, 1)

        answer = (payload.get("answers") or {}).get(QUESTION_ID)
        if not isinstance(answer, dict):
            return Response(
                parsed=None, valid=False, latency_ms=latency, cold=cold,
                raw=str(payload)[:800], error="no answer for the question",
                prompt_tokens=usage.get("input_tokens"), extra=extra,
            )
        choice = answer.get("choice")
        probs = answer.get("probabilities")
        if isinstance(probs, dict):
            probs = {str(k): float(v) for k, v in probs.items()}
            extra["confidence"] = answer.get("confidence")
        else:
            probs = None
        if choice not in INTENTS:
            # The server constrains the answer to the criteria it was given,
            # so this should not happen -- which is why it is worth recording
            # loudly if it ever does.
            return Response(
                parsed=None, valid=False, latency_ms=latency, cold=cold,
                probabilities=probs, raw=str(answer)[:800],
                error=f"choice {choice!r} is not one of the six intents",
                prompt_tokens=usage.get("input_tokens"), extra=extra,
            )
        return Response(
            parsed={"intent": choice},
            valid=True,
            latency_ms=latency,
            cold=cold,
            probabilities=probs,
            raw=str(answer)[:400],
            prompt_tokens=usage.get("input_tokens"),
            completion_tokens=usage.get("output_tokens"),
            extra=extra,
        )


class LlamaServerSystemOneAudio(LlamaServerSystemOne):
    """#19's third shape: voice note straight to a typed intent, one hop."""

    def __init__(self, name: str, base_url: str, model: str, **kw: Any) -> None:
        kw.pop("audio", None)
        super().__init__(name, base_url, model, audio=True, **kw)
