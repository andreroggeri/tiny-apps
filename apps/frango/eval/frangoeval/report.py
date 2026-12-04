"""Printing a result so two runs can be compared by eye.

Plain text on purpose: these numbers get pasted into GitHub issues, which is
where they actually live.
"""

from __future__ import annotations

from typing import Any, Sequence


def _ms(v: float | None) -> str:
    return "—" if v is None else f"{v:,.0f}"


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:5.1f}%"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h)
              for i, h in enumerate(headers)]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths)).rstrip()
    sep = "  ".join("-" * w for w in widths)
    body = "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows)
    return f"{line}\n{sep}\n{body}"


def provenance(p: dict[str, Any]) -> str:
    bits = [
        f"backend   {p.get('backend')}  ({p.get('kind')})",
        f"model     {p.get('model')}" + (f"  quant {p['quant']}" if p.get("quant") else ""),
        f"server    {p.get('endpoint') or '—'}" + (f"  build {p['build']}" if p.get("build") else ""),
        f"task      {p.get('task')} / {p.get('input_mode')}"
        f"  prompt {p.get('prompt_version')}  schema {p.get('schema_version')}",
        f"run       {p.get('run_started')}",
    ]
    if p.get("asr_model"):
        bits.insert(2, f"asr       {p['asr_model']}  @ {p.get('asr_endpoint')}")
    return "\n".join(bits)


def render(result: dict[str, Any]) -> str:
    s = result["summary"]
    out = [provenance(result["provenance"]), ""]
    out.append(f"{result['n_cases']} cases, {result['wall_seconds']}s wall")
    if result.get("skipped"):
        out.append(f"skipped {len(result['skipped'])}: {', '.join(result['skipped'][:6])}"
                   + (" …" if len(result["skipped"]) > 6 else ""))
    out.append("")

    v = s["validity"]
    out.append(f"VALIDITY   {_pct(v['rate'])}  ({v['valid']}/{v['n']} well-formed)")
    for reason, n in (v["failures"] or {}).items():
        out.append(f"           {n:>3}x {reason}")

    lat = s["latency"]
    out.append("")
    out.append(
        f"LATENCY    warm p50 {_ms(lat['p50_ms'])} ms   p95 {_ms(lat['p95_ms'])} ms   "
        f"max {_ms(lat['max_ms'])} ms   (n={lat['n_warm']})"
    )
    if lat["n_cold"]:
        out.append(
            f"           cold p50 {_ms(lat['cold_p50_ms'])} ms   max {_ms(lat['cold_max_ms'])} ms   "
            f"(n={lat['n_cold']})"
        )
        out.append(f"           reload cliff +{_ms(lat['cold_penalty_ms'])} ms over warm p50")
    else:
        out.append("           cold: not observed in this run — the model was already resident.")
    if lat["n_unknown_state"]:
        out.append(f"           {lat['n_unknown_state']} calls with unknown load state (counted as warm)")

    if s.get("routing"):
        r = s["routing"]
        out += ["", f"ROUTING    {_pct(r['accuracy'])} overall  (n={r['n']})"]
        rows = [[k, str(v["n"]), _pct(v["accuracy"])] for k, v in r["per_intent"].items()]
        out.append(_table(["intent", "n", "accuracy"], rows))
        confused = {k: v for k, v in r["confusion"].items()
                    if any(got != k for got in v)}
        if confused:
            out.append("")
            out.append("           mistaken for:")
            for exp, got in confused.items():
                wrong = ", ".join(f"{g}×{n}" for g, n in got.items() if g != exp)
                if wrong:
                    out.append(f"           {exp} → {wrong}")

    if s.get("extraction"):
        e = s["extraction"]
        out += ["", f"EXTRACTION {_pct(e['exact_row_accuracy'])} rows fully correct  (n={e['n']})"]
        rows = [[f, str(v["n"]), _pct(v["accuracy"])] for f, v in e["per_field"].items()]
        out.append(_table(["field", "n", "accuracy"], rows))

    if s.get("calibration"):
        c = s["calibration"]
        out += [
            "",
            f"CALIBRATION Brier {c['brier_top_label']:.4f} (top label)  "
            f"multiclass {c['brier_multiclass']:.4f}  ECE {c['ece']:.4f}  MCE {c['mce']:.4f}",
        ]
        rows = [[b["bin"], str(b["n"]), f"{b['confidence']:.3f}", f"{b['accuracy']:.3f}"]
                for b in c["reliability"]]
        out.append(_table(["confidence bin", "n", "mean conf", "accuracy"], rows))
    elif (result["provenance"].get("task") == "route"):
        out += ["", "CALIBRATION not measurable — this backend emits no probabilities."]

    if s.get("cost"):
        c = s["cost"]
        out += ["", f"COST       ${c['usd_per_1k_calls']:.3f} per 1,000 calls  "
                    f"(${c['usd_total']:.5f} over {c['n_priced']} calls)"]

    return "\n".join(out)


def render_curve(result: dict[str, Any]) -> str:
    p = result["provenance"]
    out = [
        f"backend   {p.get('backend')}  ({p.get('kind')})",
        f"model     {p.get('model')}",
        f"shots     {p.get('shot_strategy')}   prompt {p.get('prompt_version')}",
        f"run       {p.get('run_started')}",
        "",
        "ACCURACY AGAINST NUMBER OF LABELLED EXAMPLES",
    ]
    rows = []
    for pt in result["points"]:
        bar = "█" * round((pt["accuracy"] or 0) * 40)
        rows.append([str(pt["n_examples"]), _pct(pt["accuracy"]), _pct(pt["validity"]),
                     _ms(pt["p50_ms"]), _ms(pt["p95_ms"]), bar])
    out.append(_table(["labels", "accuracy", "valid", "p50 ms", "p95 ms", ""], rows))
    return "\n".join(out)
