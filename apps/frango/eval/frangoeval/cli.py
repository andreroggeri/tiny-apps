"""One command, comparable output. That is most of what re-runnable means."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import backends as be
from . import cases as cs
from . import report, runner, schemas
from .shots import Embedder, STRATEGIES

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "backends.yaml"
DEFAULT_CASES = ROOT / "cases" / "real"
FALLBACK_CASES = ROOT / "cases" / "synthetic"
DEFAULT_RESULTS = ROOT / "results"


def _corpus(arg: str | None) -> Path:
    if arg:
        p = Path(arg)
        if not p.exists():
            sys.exit(f"corpus {p} does not exist")
        return p
    if DEFAULT_CASES.exists() and any(DEFAULT_CASES.rglob("*.yaml")):
        return DEFAULT_CASES
    print(
        f"note: {DEFAULT_CASES} is empty, falling back to the synthetic corpus.\n"
        "      Synthetic numbers are for checking the harness, not for reporting.",
        file=sys.stderr,
    )
    return FALLBACK_CASES


def _load(args) -> tuple[list[cs.Case], Path]:
    root = _corpus(args.corpus)
    try:
        loaded = cs.load(root)
    except cs.CaseError as exc:
        sys.exit(f"corpus error: {exc}")
    if not loaded:
        sys.exit(f"no cases found under {root}")
    return loaded, root


def _embedder(args) -> Embedder | None:
    if args.shots != "knn":
        return None
    return Embedder(args.embed_url, args.embed_model)


def cmd_run(args) -> int:
    loaded, root = _load(args)
    selected = cs.select(loaded, task=args.task, audio_only=args.audio, tags=tuple(args.tag or ()))
    if not selected:
        sys.exit(f"no cases under {root} match task={args.task} audio={args.audio}")
    config = be.load_config(Path(args.config))
    embedder = _embedder(args)
    failures = 0
    for name in args.backend:
        backend = be.build(name, config)
        try:
            result = runner.run(
                backend, selected, args.task,
                audio=args.audio, repeats=args.repeats,
                warmup=not args.no_warmup,
                n_examples=args.shot_count, strategy=args.shots,
                embedder=embedder, seed=args.seed,
            )
        finally:
            backend.close()
        result["corpus"] = str(root)
        print()
        print(report.render(result))
        print()
        if not args.no_write:
            path = runner.write(result, Path(args.results), f"{args.task}-{name}")
            print(f"written: {path}")
        if (result["summary"]["validity"]["rate"] or 0) < 1.0:
            failures += 1
    if embedder:
        embedder.close()
    return 0 if not args.strict else min(failures, 1)


def cmd_curve(args) -> int:
    loaded, root = _load(args)
    selected = cs.select(loaded, task="route", tags=tuple(args.tag or ()))
    config = be.load_config(Path(args.config))
    embedder = _embedder(args)
    counts = [int(x) for x in args.counts.split(",")]
    for name in args.backend:
        backend = be.build(name, config)
        try:
            result = runner.curve(
                backend, selected, counts=counts, strategy=args.shots,
                embedder=embedder, seed=args.seed,
            )
        finally:
            backend.close()
        result["corpus"] = str(root)
        print()
        print(report.render_curve(result))
        print()
        if not args.no_write:
            print(f"written: {runner.write(result, Path(args.results), f'curve-{name}')}")
    if embedder:
        embedder.close()
    return 0


def cmd_cases(args) -> int:
    loaded, root = _load(args)
    by_intent: dict[str, int] = {}
    for c in loaded:
        by_intent[c.intent] = by_intent.get(c.intent, 0) + 1
    print(f"{len(loaded)} cases under {root}")
    print(f"  with extraction: {sum(1 for c in loaded if c.has_extraction)}")
    print(f"  with audio:      {sum(1 for c in loaded if c.has_audio)}")
    print("  by intent:")
    for intent in schemas.INTENTS:
        print(f"    {intent:<16} {by_intent.get(intent, 0)}")
    unused = set(by_intent) - set(schemas.INTENTS)
    if unused:
        print(f"  !! labels outside the intent set: {sorted(unused)}")
    if args.verbose:
        for c in loaded:
            print(f"  {c.id:<22} {c.intent:<16} {'audio' if c.has_audio else '     '}  {c.text}")
    return 0


def cmd_collect(args) -> int:
    from .collect import serve

    root = Path(args.corpus) if args.corpus else DEFAULT_CASES
    serve(
        root,
        host=args.host,
        port=args.port,
        transcribe_url=None if args.no_transcribe else args.transcribe_url,
        transcribe_model=args.transcribe_model,
        open_browser=not args.no_open,
    )
    return 0


def cmd_backends(args) -> int:
    config = be.load_config(Path(args.config))
    for name, spec in config.items():
        print(f"{name:<28} {spec.get('kind','?'):<22} {spec.get('model','')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="frango-eval",
        description="Measurement harness for frango. Dev-only; nothing here ships.",
    )
    # Shared by every subcommand, so the flags work wherever they are typed.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=str(DEFAULT_CONFIG))
    common.add_argument("--corpus", default=None,
                        help="case file or directory (default: cases/real, else cases/synthetic)")
    common.add_argument("--results", default=str(DEFAULT_RESULTS))
    common.add_argument("--no-write", action="store_true")
    common.add_argument("--tag", action="append", help="only cases carrying this tag (repeatable)")
    common.add_argument("--seed", type=int, default=0)
    common.add_argument("--shots", choices=STRATEGIES, default="none")
    common.add_argument("--embed-url", default="http://192.168.15.5:8080")
    common.add_argument("--embed-model", default="embeddinggemma-300M-Q8_0")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", parents=[common],
                       help="one task, one corpus, one or more backends")
    r.add_argument("backend", nargs="+")
    r.add_argument("--task", choices=schemas.TASKS, default="extract")
    r.add_argument("--audio", action="store_true", help="send the voice note, not the text")
    r.add_argument("--repeats", type=int, default=1, help="repeat the corpus, for latency spread")
    r.add_argument("--no-warmup", action="store_true",
                   help="keep the first (possibly cold) call in the figures")
    r.add_argument("--shot-count", type=int, default=0)
    r.add_argument("--strict", action="store_true", help="exit non-zero if anything was malformed")
    r.set_defaults(func=cmd_run)

    c = sub.add_parser("curve", parents=[common],
                       help="accuracy against number of labelled examples (#20)")
    c.add_argument("backend", nargs="+")
    c.add_argument("--counts", default="0,8,16,32,64")
    c.set_defaults(func=cmd_curve)

    k = sub.add_parser("cases", parents=[common], help="what the corpus holds")
    k.add_argument("-v", "--verbose", action="store_true")
    k.set_defaults(func=cmd_cases)

    b = sub.add_parser("backends", parents=[common], help="what backends.yaml defines")
    b.set_defaults(func=cmd_backends)

    co = sub.add_parser(
        "collect", parents=[common],
        help="record the real corpus in a local page",
        description=(
            "Serves a page that names a situation, records you saying it, "
            "transcribes the recording so you correct text instead of typing "
            "it, takes your labels, and writes a case into cases/real/. "
            "The microphone needs a secure context, so use the localhost URL "
            "it prints -- over the LAN from a phone the browser will refuse "
            "to record."
        ),
    )
    co.add_argument("--port", type=int, default=8765)
    co.add_argument("--host", default="127.0.0.1")
    co.add_argument("--no-open", action="store_true", help="don't open a browser")
    co.add_argument("--no-transcribe", action="store_true",
                    help="type the text yourself instead of correcting a transcript")
    co.add_argument("--transcribe-url", default="http://192.168.15.5:8080")
    co.add_argument("--transcribe-model", default="gemma-4-E4B-it-Q4_K_M")
    co.set_defaults(func=cmd_collect)

    args = p.parse_args(argv)
    if args.cmd == "curve" and args.shots == "none":
        args.shots = "knn"
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
