"""The case format, and its loader.

One format serves all three questions. A case is an input (text, optionally
with audio alongside), the expected intent, the expected extraction, and tags.
#20 reads the intent, #11 reads the extraction, #19 reads the audio and the
same expectations. If it needed three formats the harness would be wrong.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any, Iterator

import yaml

from .schemas import INTENTS

# Fields compared one by one when scoring extraction. Flattened, because an
# aggregate that says "73% correct" hides which field breaks -- and knowing
# that the load is right while the RIR is wrong is the whole point.
EXTRACT_FIELDS = ("exercise", "set_count", "load_kind", "load_value", "reps", "rir", "role")


class CaseError(ValueError):
    """A case file that cannot be trusted. Loud, because a silently wrong
    label poisons every number measured against it."""


@dataclasses.dataclass(frozen=True, slots=True)
class Case:
    id: str
    text: str
    intent: str
    extract: dict[str, Any] | None
    audio: Path | None
    tags: tuple[str, ...]
    source: Path

    @property
    def has_audio(self) -> bool:
        return self.audio is not None

    @property
    def has_extraction(self) -> bool:
        return self.extract is not None


def _as_path(raw: Any, base: Path) -> Path | None:
    if raw in (None, ""):
        return None
    p = Path(str(raw))
    return p if p.is_absolute() else (base / p)


def _check_extract(cid: str, ex: dict[str, Any]) -> None:
    if not isinstance(ex, dict):
        raise CaseError(f"{cid}: extract must be a mapping")
    unknown = set(ex) - {"exercise", "sets"}
    if unknown:
        raise CaseError(f"{cid}: unknown extract keys {sorted(unknown)}")
    sets = ex.get("sets") or []
    if not isinstance(sets, list):
        raise CaseError(f"{cid}: extract.sets must be a list")
    for i, s in enumerate(sets):
        if not isinstance(s, dict):
            raise CaseError(f"{cid}: set {i} must be a mapping")
        bad = set(s) - {"load", "reps", "rir", "role"}
        if bad:
            raise CaseError(f"{cid}: set {i} has unknown keys {sorted(bad)}")
        role = s.get("role")
        if role is not None and role not in ("working", "warmup", "drop", "unknown"):
            raise CaseError(f"{cid}: set {i} role {role!r} is not a glossary role")
        load = s.get("load")
        if load is not None:
            if not isinstance(load, dict) or set(load) - {"kind", "value"}:
                raise CaseError(f"{cid}: set {i} load must be {{kind, value}}")
            if load.get("kind") not in ("kg", "pin", "added", "bodyweight", "unknown", None):
                raise CaseError(f"{cid}: set {i} load.kind {load.get('kind')!r} unknown")


def _one(raw: dict[str, Any], source: Path) -> Case:
    cid = str(raw.get("id") or "").strip()
    if not cid:
        raise CaseError(f"{source}: a case has no id")
    text = raw.get("text")
    if not isinstance(text, str) or not text.strip():
        raise CaseError(f"{cid}: text is required and must be a non-empty string")
    intent = raw.get("intent")
    if intent not in INTENTS:
        raise CaseError(f"{cid}: intent {intent!r} is not one of {list(INTENTS)}")
    extract = raw.get("extract")
    if extract is not None:
        _check_extract(cid, extract)
    audio = _as_path(raw.get("audio"), source.parent)
    if audio is not None and not audio.exists():
        raise CaseError(f"{cid}: audio file {audio} does not exist")
    tags = raw.get("tags") or []
    if not isinstance(tags, list):
        raise CaseError(f"{cid}: tags must be a list")
    return Case(
        id=cid,
        text=text.strip(),
        intent=intent,
        extract=extract,
        audio=audio,
        tags=tuple(str(t) for t in tags),
        source=source,
    )


def load_file(path: Path) -> list[Case]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(doc, dict) or "cases" not in doc:
        raise CaseError(f"{path}: expected a mapping with a 'cases' key")
    return [_one(raw, path) for raw in doc["cases"]]


def load(root: Path) -> list[Case]:
    """Every case under `root`, in a stable order, ids checked for collisions."""
    if root.is_file():
        files = [root]
    else:
        files = sorted(p for p in root.rglob("*.yaml") if p.is_file())
    cases: list[Case] = []
    seen: dict[str, Path] = {}
    for f in files:
        for c in load_file(f):
            if c.id in seen:
                raise CaseError(f"duplicate case id {c.id!r} in {f} and {seen[c.id]}")
            seen[c.id] = f
            cases.append(c)
    return cases


def select(
    cases: list[Case],
    *,
    task: str,
    audio_only: bool = False,
    tags: tuple[str, ...] = (),
) -> list[Case]:
    out: Iterator[Case] = iter(cases)
    if task == "extract":
        out = (c for c in out if c.has_extraction)
    if audio_only:
        out = (c for c in out if c.has_audio)
    if tags:
        out = (c for c in out if set(tags) & set(c.tags))
    return list(out)


# ------------------------------------------------------- flattening to fields


def flatten_extract(ex: dict[str, Any] | None) -> dict[str, Any]:
    """One extraction to the flat fields accuracy is scored on.

    Only the first set's fields are compared field-by-field; `set_count`
    carries whether the model saw the right number of sets, which is the part
    that actually breaks on drop sets and multi-set messages.
    """
    if not isinstance(ex, dict):
        return {f: None for f in EXTRACT_FIELDS}
    sets = ex.get("sets") or []
    first = sets[0] if sets and isinstance(sets[0], dict) else {}
    load = first.get("load") or {}
    if not isinstance(load, dict):
        load = {}
    return {
        "exercise": _norm_text(ex.get("exercise")),
        "set_count": len(sets),
        "load_kind": load.get("kind"),
        "load_value": _norm_num(load.get("value")),
        "reps": _norm_num(first.get("reps")),
        "rir": _norm_num(first.get("rir")),
        "role": first.get("role"),
    }


def _norm_text(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip().lower()
    return s or None


def _norm_num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
