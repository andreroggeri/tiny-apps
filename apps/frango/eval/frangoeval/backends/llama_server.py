"""llama-server's OpenAI-compatible API on pharos.

Two paths, measured separately on purpose: `json_schema` compiles to a GBNF
grammar enforced from the first token, so conforming output is guaranteed;
`tools` depends on the model's chat template and can be ignored silently by a
model whose template carries no tool syntax. They behave differently and a
single number across both would hide which one failed.

A third adapter sends audio to the multimodal models, so a one-hop voice path
is measured on the same ground truth as the two-hop one.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import time
from pathlib import Path
from typing import Any

import httpx

from .. import audio as audio_mod
from .. import prompts, schemas
from .base import Call, Response, quant_of


class LlamaServer:
    """Shared plumbing for the three llama-server adapters."""

    #: "schema" | "tools" | "audio"
    mode = "schema"

    def __init__(
        self,
        name: str,
        base_url: str,
        model: str,
        *,
        timeout: float = 300.0,
        temperature: float = 0.0,
        thinking: bool = False,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.thinking = thinking
        self.extra_body = extra_body or {}
        self.http = httpx.Client(timeout=timeout)
        self._build: str | None = None
        self._convert_ms: float = 0.0

    # ------------------------------------------------------------ router

    def build_info(self) -> str | None:
        """The llama.cpp build the number was measured against."""
        if self._build is None:
            try:
                r = self.http.get(f"{self.base_url}/props", timeout=10)
                self._build = str(r.json().get("build_info") or "")
            except Exception:
                self._build = ""
        return self._build or None

    def is_loaded(self) -> bool | None:
        """Whether the router currently holds this model.

        `max_instances` is 4 and autoload is on, so a model gets evicted and
        reloaded without anyone asking -- and that reload lands between gym
        sets. Reading the state before each call is what lets a cold number be
        reported apart from a warm one instead of being averaged into it.
        """
        try:
            r = self.http.get(f"{self.base_url}/v1/models", timeout=10)
            for m in r.json().get("data", []):
                if m.get("id") == self.model or self.model in (m.get("aliases") or []):
                    return str((m.get("status") or {}).get("value", "")) == "loaded"
        except Exception:
            return None
        return None

    # ----------------------------------------------------------- interface

    def supports(self, call: Call) -> bool:
        if self.mode == "audio":
            return call.audio is not None
        return call.audio is None and call.text is not None

    def provenance(self) -> dict[str, Any]:
        return {
            "backend": self.name,
            "kind": f"llama-server:{self.mode}",
            "endpoint": self.base_url,
            "model": self.model,
            "quant": quant_of(self.model),
            "build": self.build_info(),
            "temperature": self.temperature,
        }

    def close(self) -> None:
        self.http.close()

    # --------------------------------------------------------------- body

    def _messages(self, call: Call) -> list[dict[str, Any]]:
        system = prompts.SYSTEM[call.task]
        if self.mode == "audio" and call.audio is not None:
            # An OGG straight off Telegram is rejected by the server, so the
            # ffmpeg hop is paid here too. Its cost is recorded, not hidden.
            prepared, self._convert_ms = audio_mod.prepare(call.audio)
            return [
                {"role": "system", "content": system + prompts.AUDIO_SUFFIX},
                *call.examples,
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": base64.b64encode(prepared.read_bytes()).decode(),
                                "format": prepared.suffix.lstrip(".") or "wav",
                            },
                        }
                    ],
                },
            ]
        return [
            {"role": "system", "content": system},
            *call.examples,
            {"role": "user", "content": call.text or ""},
        ]

    def _body(self, call: Call) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages(call),
            "temperature": self.temperature,
            "chat_template_kwargs": {"enable_thinking": self.thinking},
        }
        if self.mode == "tools":
            body["tools"] = [schemas.TOOL[call.task]]
            body["tool_choice"] = "required"
        else:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schemas.SCHEMA_NAME[call.task],
                    "schema": schemas.JSON_SCHEMA[call.task],
                    "strict": True,
                },
            }
        body.update(self.extra_body)
        return body

    # ---------------------------------------------------------------- run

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
            r = self.http.post(f"{self.base_url}/v1/chat/completions", json=body)
        except Exception as exc:  # noqa: BLE001 - a dead backend is a result
            return Response(
                parsed=None,
                valid=False,
                latency_ms=(time.perf_counter() - started) * 1000,
                cold=cold,
                error=f"{type(exc).__name__}: {exc}",
            )
        latency = (time.perf_counter() - started) * 1000
        if r.status_code != 200:
            return Response(
                parsed=None,
                valid=False,
                latency_ms=latency,
                cold=cold,
                raw=r.text[:800],
                error=f"HTTP {r.status_code}",
            )
        return self._parse(r.json(), latency, cold)

    def _parse(self, payload: dict[str, Any], latency: float, cold: bool | None) -> Response:
        usage = payload.get("usage") or {}
        common = dict(
            latency_ms=latency,
            cold=cold,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            extra={"served_model": payload.get("model"),
                   **({"convert_ms": round(self._convert_ms, 1)} if self._convert_ms else {})},
        )
        choices = payload.get("choices") or []
        if not choices:
            return Response(parsed=None, valid=False, error="no choices", **common)
        message = choices[0].get("message") or {}

        if self.mode == "tools":
            calls = message.get("tool_calls") or []
            if not calls:
                # The failure this path exists to catch: a model whose chat
                # template has no tool syntax answers in prose and llama.cpp
                # drops the tools array without complaining.
                return Response(
                    parsed=None,
                    valid=False,
                    raw=(message.get("content") or "")[:800],
                    error="no tool_calls",
                    **common,
                )
            raw = ((calls[0].get("function") or {}).get("arguments")) or ""
        else:
            raw = message.get("content") or ""

        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError):
            return Response(parsed=None, valid=False, raw=raw[:800], error="invalid JSON", **common)
        if not isinstance(parsed, dict):
            return Response(parsed=None, valid=False, raw=raw[:800], error="not an object", **common)
        return Response(parsed=parsed, valid=True, raw=raw[:800], **common)


class LlamaServerSchema(LlamaServer):
    mode = "schema"


class LlamaServerTools(LlamaServer):
    mode = "tools"


class LlamaServerAudio(LlamaServer):
    """One hop: the voice note goes straight in, the typed row comes out.

    Whether the grammar guarantee survives an audio input is exactly what #19
    asks, so this reuses the `json_schema` path rather than assuming it.
    """

    mode = "audio"
