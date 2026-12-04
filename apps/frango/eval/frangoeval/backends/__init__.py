"""Backend registry: `backends.yaml` in, ready backends out.

A new model is a line of config. A new *kind* of backend is one adapter and
one entry in `_KINDS`. That is the whole extensibility story, and it is the
part that has to hold when this gets re-run against next week's release.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .asr import Transcriber, TwoHop
from .base import Backend, Call, Response, quant_of
from .laya import LayaDecision
from .llama_server import LlamaServerAudio, LlamaServerSchema, LlamaServerTools
from .openrouter import OpenRouter
from .systemone import LlamaServerSystemOne, LlamaServerSystemOneAudio

__all__ = [
    "Backend", "Call", "Response", "quant_of",
    "build", "load_config", "KINDS",
]

_SIMPLE = {
    "llama_server_schema": LlamaServerSchema,
    "llama_server_tools": LlamaServerTools,
    "llama_server_audio": LlamaServerAudio,
    "openrouter": OpenRouter,
    "laya": LayaDecision,
    "llama_server_systemone": LlamaServerSystemOne,
    "llama_server_systemone_audio": LlamaServerSystemOneAudio,
}

KINDS = tuple(sorted({*_SIMPLE, "two_hop"}))


class ConfigError(ValueError):
    pass


def load_config(path: Path) -> dict[str, dict[str, Any]]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    backends = doc.get("backends")
    if not isinstance(backends, dict):
        raise ConfigError(f"{path}: expected a 'backends' mapping")
    return backends


def build(name: str, config: dict[str, dict[str, Any]]) -> Backend:
    """One named backend, with its dependencies built first."""
    if name not in config:
        raise ConfigError(f"unknown backend {name!r}; have {sorted(config)}")
    spec = dict(config[name])
    kind = spec.pop("kind", None)
    if kind is None:
        raise ConfigError(f"{name}: missing 'kind' (one of {list(KINDS)})")

    if kind == "two_hop":
        asr_spec = dict(spec.pop("asr", {}) or {})
        if not asr_spec:
            raise ConfigError(f"{name}: two_hop needs an 'asr' block")
        inner_name = spec.pop("text", None)
        if not inner_name:
            raise ConfigError(f"{name}: two_hop needs 'text' naming a text backend")
        asr = Transcriber(name=f"{name}.asr", **asr_spec)
        return TwoHop(name, asr, build(inner_name, config))

    cls = _SIMPLE.get(kind)
    if cls is None:
        raise ConfigError(f"{name}: unknown kind {kind!r}; have {list(KINDS)}")
    return cls(name=name, **spec)
