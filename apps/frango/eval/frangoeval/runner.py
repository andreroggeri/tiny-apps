"""Pointing a backend at a corpus, and writing down everything about it.

Provenance travels with every single record, not with the run: a run can mix
backends and a model can be swapped underneath the router between calls.
Results without the build id and the quant become worthless the moment the
server is upgraded, and it will be.
"""

from __future__ import annotations

import datetime as dt
import json
import platform
import time
from pathlib import Path
from typing import Any, Sequence

from . import metrics, prompts, schemas, shots
from .backends import Backend, Call
from .cases import Case, flatten_extract
from .shots import Embedder


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def run_case(
    backend: Backend,
    case: Case,
    task: str,
    *,
    audio: bool = False,
    examples: Sequence[Case] = (),
    strategy: str = "none",
    repeat_index: int = 0,
) -> dict[str, Any]:
    call = Call(
        task=task,
        text=None if audio else case.text,
        audio=case.audio if audio else None,
        examples=shots.as_messages(examples, task),
        n_examples=len(examples),
        shot_strategy=strategy,
    )
    resp = backend.run(call)
    actual_fields = flatten_extract(resp.parsed) if (task == "extract" and resp.valid) else {}
    record: dict[str, Any] = {
        "case_id": case.id,
        "task": task,
        "input_mode": "audio" if audio else "text",
        "repeat": repeat_index,
        "n_examples": len(examples),
        "shot_strategy": strategy,
        "tags": list(case.tags),
        "expected_intent": case.intent if task == "route" else None,
        "expected_fields": flatten_extract(case.extract) if task == "extract" else None,
        "actual_fields": actual_fields,
        "parsed": resp.parsed,
        "valid": resp.valid,
        "probabilities": resp.probabilities,
        "latency_ms": round(resp.latency_ms, 1),
        "cold": resp.cold,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "error": resp.error,
        "raw": resp.raw,
        "extra": resp.extra,
    }
    return record


def run(
    backend: Backend,
    cases: Sequence[Case],
    task: str,
    *,
    audio: bool = False,
    repeats: int = 1,
    warmup: bool = True,
    n_examples: int = 0,
    strategy: str = "none",
    embedder: Embedder | None = None,
    seed: int = 0,
    progress: bool = True,
) -> dict[str, Any]:
    """One backend against one corpus, with provenance and a summary."""
    usable = [c for c in cases if backend.supports(Call(task=task, text=None if audio else c.text,
                                                        audio=c.audio if audio else None))]
    skipped = [c.id for c in cases if c not in usable]

    started = time.time()
    # The first call to an evicted model pays the load. `cold` on each record
    # keeps it out of the warm p50 by itself, but a warm-up also makes the
    # *remaining* calls comparable across backends rather than one of them
    # carrying a reload nobody asked for.
    if warmup and usable:
        run_case(backend, usable[0], task, audio=audio, repeat_index=-1)

    records: list[dict[str, Any]] = []
    prov = dict(backend.provenance())
    prov.update(
        {
            "task": task,
            "input_mode": "audio" if audio else "text",
            "prompt_version": (
                prompts.SYSTEMONE_PROMPT_VERSION
                if str(prov.get("kind", "")).startswith("llama-server:systemone")
                else prompts.PROMPT_VERSION[task]
            ),
            "schema_version": schemas.SCHEMA_VERSION[task],
            "harness_host": platform.node(),
            "run_started": _now(),
        }
    )
    for rep in range(repeats):
        for i, case in enumerate(usable):
            examples = shots.select(
                case, cases, n_examples, strategy=strategy, embedder=embedder, seed=seed
            ) if n_examples else []
            rec = run_case(
                backend, case, task, audio=audio,
                examples=examples, strategy=strategy, repeat_index=rep,
            )
            rec["provenance"] = prov
            records.append(rec)
            if progress:
                mark = "." if rec["valid"] else "x"
                print(mark, end="", flush=True)
                if (i + 1) % 50 == 0:
                    print(f" {i + 1}", flush=True)
    if progress:
        print(flush=True)

    return {
        "provenance": prov,
        "n_cases": len(usable),
        "skipped": skipped,
        "wall_seconds": round(time.time() - started, 1),
        "records": records,
        "summary": summarise(records, task),
    }


def summarise(records: Sequence[dict[str, Any]], task: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "validity": metrics.validity(records),
        "latency": metrics.latency(records).as_dict(),
        "cost": metrics.cost(records),
    }
    if task == "route":
        out["routing"] = metrics.routing(records, schemas.INTENTS)
        out["calibration"] = metrics.calibration(records)
    else:
        out["extraction"] = metrics.extraction(records)
    return out


def curve(
    backend: Backend,
    cases: Sequence[Case],
    *,
    counts: Sequence[int] = (0, 8, 16, 32, 64),
    strategy: str = "knn",
    embedder: Embedder | None = None,
    seed: int = 0,
    progress: bool = True,
) -> dict[str, Any]:
    """#20's deliverable: accuracy against number of labelled examples.

    A curve, not a number -- how many labels buy how much accuracy, and where
    labelling stops paying. Selection is leave-one-out, so a point on the
    curve is never a case retrieving its own answer.
    """
    points = []
    pool = len(cases) - 1
    for k in counts:
        if k > pool:
            continue
        if progress:
            print(f"  k={k} ", end="", flush=True)
        r = run(
            backend, cases, "route",
            n_examples=k, strategy=strategy if k else "none",
            embedder=embedder, seed=seed, progress=progress,
        )
        points.append(
            {
                "n_examples": k,
                "accuracy": r["summary"]["routing"]["accuracy"],
                "validity": r["summary"]["validity"]["rate"],
                "p50_ms": r["summary"]["latency"]["p50_ms"],
                "p95_ms": r["summary"]["latency"]["p95_ms"],
                "per_intent": r["summary"]["routing"]["per_intent"],
            }
        )
    return {
        "provenance": {**backend.provenance(), "shot_strategy": strategy,
                       "prompt_version": prompts.ROUTE_PROMPT_VERSION,
                       "schema_version": schemas.ROUTE_SCHEMA_VERSION,
                       "run_started": _now()},
        "points": points,
    }


def write(result: dict[str, Any], out_dir: Path, label: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}-{label}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
