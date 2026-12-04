"""OpenRouter: the hosted comparison.

Same OpenAI shape as llama-server, so it inherits the whole client; what it
adds is price. Cost per thousand calls is the only metric a local model never
has to answer, and it is the one that decides whether a hosted fallback is
allowed to exist.
"""

from __future__ import annotations

import os
from typing import Any

from .base import Call, Response
from .llama_server import LlamaServer


class OpenRouter(LlamaServer):
    mode = "schema"

    def __init__(
        self,
        name: str,
        model: str,
        *,
        base_url: str = "https://openrouter.ai/api",
        api_key_env: str = "OPENROUTER_API_KEY",
        prompt_usd_per_mtok: float | None = None,
        completion_usd_per_mtok: float | None = None,
        tools: bool = False,
        **kw: Any,
    ) -> None:
        super().__init__(name, base_url, model, **kw)
        self.mode = "tools" if tools else "schema"
        self.api_key_env = api_key_env
        self.prompt_usd = prompt_usd_per_mtok
        self.completion_usd = completion_usd_per_mtok
        key = os.environ.get(api_key_env, "")
        if key:
            self.http.headers["Authorization"] = f"Bearer {key}"

    def build_info(self) -> str | None:
        return None

    def is_loaded(self) -> bool | None:
        # Hosted: nothing to evict, so there is no cold/warm distinction to
        # record. Leaving it unknown is honest; claiming "warm" is not.
        return None

    def provenance(self) -> dict[str, Any]:
        return {
            "backend": self.name,
            "kind": f"openrouter:{self.mode}",
            "endpoint": self.base_url,
            "model": self.model,
            "quant": None,
            "build": None,
            "temperature": self.temperature,
            "priced": self.prompt_usd is not None,
        }

    def run(self, call: Call) -> Response:
        if not os.environ.get(self.api_key_env):
            return Response(
                parsed=None,
                valid=False,
                latency_ms=0.0,
                error=f"{self.api_key_env} is not set",
            )
        resp = super().run(call)
        if self.prompt_usd is not None and resp.prompt_tokens is not None:
            resp.cost_usd = (
                (resp.prompt_tokens / 1e6) * self.prompt_usd
                + ((resp.completion_tokens or 0) / 1e6) * (self.completion_usd or 0.0)
            )
        return resp
