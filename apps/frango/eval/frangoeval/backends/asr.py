"""The two-hop voice path: audio -> transcript -> a text backend.

This is the shape #7 assumed and #19 doubts. Scored against exactly the same
ground truth as the one-hop audio backend, which is the only way the
comparison means anything.

Latency is reported end to end, because that is what the user waits for, with
the transcription leg kept alongside so it is visible which hop costs what.
The transcript itself is kept on every result: a stored transcript is
debuggable and auditable, and whether losing it matters is one of the things
#19 has to weigh.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx

from .base import Backend, Call, Response


class Transcriber:
    """OpenAI-compatible `/audio/transcriptions`. Serves Groq and the
    whisper-server on pharos alike -- they differ by URL and by whether a key
    is needed."""

    def __init__(
        self,
        name: str,
        base_url: str,
        model: str,
        *,
        api_key_env: str | None = None,
        language: str = "pt",
        timeout: float = 120.0,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key_env = api_key_env
        self.language = language
        self.http = httpx.Client(timeout=timeout)
        key = os.environ.get(api_key_env or "", "")
        if key:
            self.http.headers["Authorization"] = f"Bearer {key}"

    def transcribe(self, audio: Path) -> tuple[str | None, float, str | None]:
        if self.api_key_env and not os.environ.get(self.api_key_env):
            return None, 0.0, f"{self.api_key_env} is not set"
        started = time.perf_counter()
        try:
            with audio.open("rb") as fh:
                r = self.http.post(
                    f"{self.base_url}/audio/transcriptions",
                    files={"file": (audio.name, fh, "application/octet-stream")},
                    data={"model": self.model, "language": self.language},
                )
        except Exception as exc:  # noqa: BLE001
            return None, (time.perf_counter() - started) * 1000, f"{type(exc).__name__}: {exc}"
        ms = (time.perf_counter() - started) * 1000
        if r.status_code != 200:
            return None, ms, f"ASR HTTP {r.status_code}: {r.text[:200]}"
        try:
            return (r.json().get("text") or "").strip(), ms, None
        except ValueError:
            return None, ms, "ASR returned non-JSON"

    def provenance(self) -> dict[str, Any]:
        return {"asr_model": self.model, "asr_endpoint": self.base_url, "asr_language": self.language}

    def close(self) -> None:
        self.http.close()


class TwoHop:
    """A transcriber in front of any text backend."""

    def __init__(self, name: str, asr: Transcriber, text_backend: Backend) -> None:
        self.name = name
        self.asr = asr
        self.text = text_backend

    def supports(self, call: Call) -> bool:
        return call.audio is not None

    def provenance(self) -> dict[str, Any]:
        p = dict(self.text.provenance())
        p.update(self.asr.provenance())
        p["backend"] = self.name
        p["kind"] = "two-hop:asr+" + str(p.get("kind", "text"))
        return p

    def run(self, call: Call) -> Response:
        assert call.audio is not None
        transcript, asr_ms, err = self.asr.transcribe(call.audio)
        if transcript is None:
            return Response(
                parsed=None, valid=False, latency_ms=asr_ms, error=err or "ASR failed",
                extra={"asr_ms": round(asr_ms, 1)},
            )
        inner = self.text.run(Call(task=call.task, text=transcript, audio=None))
        inner.latency_ms += asr_ms
        inner.extra = dict(inner.extra)
        inner.extra["asr_ms"] = round(asr_ms, 1)
        inner.extra["transcript"] = transcript
        return inner

    def close(self) -> None:
        self.asr.close()
        self.text.close()
