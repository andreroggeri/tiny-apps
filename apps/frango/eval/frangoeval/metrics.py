"""The numbers that actually decide things.

Four rules shape this module, all of them from #22:

1. Accuracy is per field and per intent. An aggregate that hides which field
   breaks tells you nothing you can act on.
2. Validity is scored apart from accuracy. Malformed and wrong are different
   failures with different fixes.
3. Latency is p50 *and* p95, with cold calls kept out of the warm figures and
   reported on their own. The router evicts models; that cliff lands between
   sets, and averaging it away is how it stops being visible.
4. Anything emitting probabilities gets Brier and ECE. A threshold on an
   uncalibrated confidence is a threshold on nothing.
"""

from __future__ import annotations

import dataclasses
import math
from collections import Counter, defaultdict
from typing import Any, Iterable, Sequence

from .cases import EXTRACT_FIELDS

# ------------------------------------------------------------------ latency


def percentile(values: Sequence[float], p: float) -> float | None:
    """Linear-interpolated percentile. `p` in 0..100."""
    xs = sorted(v for v in values if v is not None)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * (p / 100.0)
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return xs[int(k)]
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


@dataclasses.dataclass(slots=True)
class Latency:
    n_warm: int
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None
    n_cold: int
    cold_p50_ms: float | None
    cold_max_ms: float | None
    #: Warm p50 subtracted from cold p50: the reload cliff, in milliseconds.
    cold_penalty_ms: float | None
    n_unknown_state: int

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def latency(records: Iterable[dict[str, Any]]) -> Latency:
    warm: list[float] = []
    cold: list[float] = []
    unknown = 0
    for r in records:
        ms = r.get("latency_ms")
        if ms is None or r.get("error"):
            continue
        state = r.get("cold")
        if state is True:
            cold.append(ms)
        elif state is False:
            warm.append(ms)
        else:
            unknown += 1
            warm.append(ms)
    warm_p50 = percentile(warm, 50)
    cold_p50 = percentile(cold, 50)
    penalty = None
    if warm_p50 is not None and cold_p50 is not None:
        penalty = cold_p50 - warm_p50
    return Latency(
        n_warm=len(warm),
        p50_ms=warm_p50,
        p95_ms=percentile(warm, 95),
        max_ms=max(warm) if warm else None,
        n_cold=len(cold),
        cold_p50_ms=cold_p50,
        cold_max_ms=max(cold) if cold else None,
        cold_penalty_ms=penalty,
        n_unknown_state=unknown,
    )


# ----------------------------------------------------------------- validity


def validity(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """How often the backend produced *something well-formed*, whatever it said.

    Kept separate from accuracy on purpose: `json_schema` compiles to a
    grammar and should sit at 1.0, while a `tools` path on a model whose chat
    template has no tool syntax sits at 0.0 and says nothing about accuracy.
    """
    n = len(records)
    valid = sum(1 for r in records if r.get("valid"))
    reasons = Counter(r.get("error") for r in records if not r.get("valid") and r.get("error"))
    return {
        "n": n,
        "valid": valid,
        "rate": (valid / n) if n else None,
        "failures": dict(reasons.most_common()),
    }


# -------------------------------------------------------------------- route


def routing(records: Sequence[dict[str, Any]], labels: Sequence[str]) -> dict[str, Any]:
    """Per-intent accuracy plus the confusion matrix.

    A misrouted message never reaches the right handler, which is a quieter
    and worse failure than a malformed call -- so which intent it was mistaken
    *for* matters as much as how often.
    """
    per = defaultdict(lambda: {"n": 0, "correct": 0})
    confusion: dict[str, Counter] = {l: Counter() for l in labels}
    scored = 0
    correct = 0
    for r in records:
        exp = r.get("expected_intent")
        if exp is None:
            continue
        got = (r.get("parsed") or {}).get("intent") if r.get("valid") else None
        per[exp]["n"] += 1
        scored += 1
        confusion.setdefault(exp, Counter())[got if got in labels else "«invalid»"] += 1
        if got == exp:
            per[exp]["correct"] += 1
            correct += 1
    for v in per.values():
        v["accuracy"] = (v["correct"] / v["n"]) if v["n"] else None
    return {
        "n": scored,
        "accuracy": (correct / scored) if scored else None,
        "per_intent": {k: dict(v) for k, v in sorted(per.items())},
        "confusion": {k: dict(v) for k, v in confusion.items() if v},
    }


# ------------------------------------------------------------------ extract


def extraction(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Field-level accuracy. 60 kg at 12 reps RIR 2 is right or wrong per field.

    A field both sides leave empty counts as correct: not saying what was not
    said is the right answer, and scoring it as a miss would punish exactly
    the behaviour the prompt asks for.
    """
    per = {f: {"n": 0, "correct": 0} for f in EXTRACT_FIELDS}
    rows = 0
    exact = 0
    for r in records:
        exp = r.get("expected_fields")
        if exp is None:
            continue
        got = r.get("actual_fields") or {}
        rows += 1
        all_right = r.get("valid", False)
        for f in EXTRACT_FIELDS:
            per[f]["n"] += 1
            if _same(exp.get(f), got.get(f)):
                per[f]["correct"] += 1
            else:
                all_right = False
        if all_right:
            exact += 1
    for v in per.values():
        v["accuracy"] = (v["correct"] / v["n"]) if v["n"] else None
    return {
        "n": rows,
        "exact_row_accuracy": (exact / rows) if rows else None,
        "per_field": per,
    }


def _same(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 1e-9
    return str(a).strip().lower() == str(b).strip().lower()


# -------------------------------------------------------------- calibration


def calibration(records: Sequence[dict[str, Any]], bins: int = 10) -> dict[str, Any] | None:
    """Brier score and expected calibration error on the predicted label.

    Only for backends that emit a distribution. Without this the router has no
    honest way to pick a confidence threshold, and a point estimate that looks
    confident is not the same as one that is right that often.
    """
    pairs: list[tuple[float, int]] = []
    brier_multi = 0.0
    n_multi = 0
    for r in records:
        probs = r.get("probabilities")
        exp = r.get("expected_intent")
        if not probs or exp is None:
            continue
        total = sum(probs.values()) or 1.0
        norm = {k: v / total for k, v in probs.items()}
        pred = max(norm, key=norm.__getitem__)
        pairs.append((norm[pred], 1 if pred == exp else 0))
        brier_multi += sum((p - (1.0 if k == exp else 0.0)) ** 2 for k, p in norm.items())
        n_multi += 1
    if not pairs:
        return None

    brier_top = sum((p - y) ** 2 for p, y in pairs) / len(pairs)
    buckets: list[list[tuple[float, int]]] = [[] for _ in range(bins)]
    for p, y in pairs:
        buckets[min(bins - 1, int(p * bins))].append((p, y))
    ece = 0.0
    mce = 0.0
    table = []
    for i, b in enumerate(buckets):
        if not b:
            continue
        conf = sum(p for p, _ in b) / len(b)
        acc = sum(y for _, y in b) / len(b)
        gap = abs(conf - acc)
        ece += (len(b) / len(pairs)) * gap
        mce = max(mce, gap)
        table.append(
            {"bin": f"{i / bins:.1f}-{(i + 1) / bins:.1f}", "n": len(b),
             "confidence": conf, "accuracy": acc}
        )
    return {
        "n": len(pairs),
        "brier_top_label": brier_top,
        "brier_multiclass": brier_multi / n_multi if n_multi else None,
        "ece": ece,
        "mce": mce,
        "reliability": table,
    }


# --------------------------------------------------------------------- cost


def cost(records: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """Cost per thousand calls, for the backends that have one."""
    priced = [r["cost_usd"] for r in records if r.get("cost_usd") is not None]
    if not priced:
        return None
    total = sum(priced)
    return {
        "n_priced": len(priced),
        "usd_total": total,
        "usd_per_1k_calls": (total / len(priced)) * 1000,
    }
