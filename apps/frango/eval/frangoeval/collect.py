"""A local page for recording the corpus.

The harness can be written without André; the corpus cannot. This serves a
page that names a *situation*, records him saying it his way, transcribes the
recording so he corrects text instead of typing it, takes his labels, and
writes a case straight into `cases/real/` in the format the harness already
reads.

The transcript is machine-typed and human-corrected, which keeps the ground
truth his: he said the words, and he signs off on them. Nothing here invents
Portuguese.

Binds to localhost by default. `getUserMedia` needs a secure context, so the
microphone works on `http://localhost` and **not** over the LAN from a phone
-- audio recorded elsewhere is imported instead, see `--help`.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import yaml

from . import audio as audio_mod
from .cases import CaseError, load
from .prompts_collect import BY_KEY, SLOTS, TOTAL, TOTAL_AUDIO
from .schemas import INTENTS

STATIC = Path(__file__).parent / "static"
#: Written by this tool; other files in cases/real/ are left alone.
CORPUS_FILE = "collected.yaml"
AUDIO_DIR = "audio"

_LOCK = threading.Lock()


# --------------------------------------------------------------------- store


class Store:
    def __init__(self, root: Path, transcriber: "Transcriber | None") -> None:
        self.root = root
        self.audio_dir = root / AUDIO_DIR
        self.path = root / CORPUS_FILE
        self.transcriber = transcriber
        self.root.mkdir(parents=True, exist_ok=True)

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        doc = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        return list(doc.get("cases") or [])

    def write(self, cases: list[dict[str, Any]]) -> None:
        header = (
            "# Recorded with `frango-eval collect`. Real gym speech: out of git.\n"
            f"# {len(cases)} cases, last written {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n"
        )
        body = yaml.safe_dump(
            {"version": 1, "cases": cases},
            allow_unicode=True, sort_keys=False, width=100,
        )
        self.path.write_text(header + body, encoding="utf-8")

    def state(self) -> dict[str, Any]:
        cases = self.read()
        done: dict[str, int] = {}
        done_audio: dict[str, int] = {}
        for c in cases:
            k = (c.get("_slot") or "")
            done[k] = done.get(k, 0) + 1
            if c.get("audio"):
                done_audio[k] = done_audio.get(k, 0) + 1
        return {
            "total": TOTAL,
            "total_audio": TOTAL_AUDIO,
            "n": len(cases),
            "n_audio": sum(1 for c in cases if c.get("audio")),
            "transcription": self.transcriber.model if self.transcriber else None,
            "corpus_path": str(self.path),
            "slots": [
                {
                    "key": s.key, "intent": s.intent, "n": s.n,
                    "situation": s.situation, "why": s.why,
                    "tags": list(s.tags), "extract": s.extract,
                    "audio": s.audio,
                    "done": done.get(s.key, 0),
                    "done_audio": done_audio.get(s.key, 0),
                }
                for s in SLOTS
            ],
            "cases": [
                {k: v for k, v in c.items() if k in ("id", "text", "intent", "audio", "_slot")}
                for c in cases
            ],
            "intents": list(INTENTS),
        }

    def next_id(self, slot_key: str, cases: list[dict[str, Any]]) -> str:
        n = sum(1 for c in cases if (c.get("_slot") or "") == slot_key) + 1
        while any(c.get("id") == f"{slot_key}-{n:02d}" for c in cases):
            n += 1
        return f"{slot_key}-{n:02d}"

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        slot_key = str(payload.get("slot") or "")
        slot = BY_KEY.get(slot_key)
        if slot is None:
            raise ValueError(f"unknown slot {slot_key!r}")
        text = str(payload.get("text") or "").strip()
        if not text:
            raise ValueError("the text is empty — say it, correct the transcript, then save")
        intent = payload.get("intent") or slot.intent
        if intent not in INTENTS:
            raise ValueError(f"intent {intent!r} is not one of the six")

        with _LOCK:
            cases = self.read()
            case_id = str(payload.get("id") or "").strip() or self.next_id(slot_key, cases)
            cases = [c for c in cases if c.get("id") != case_id]

            case: dict[str, Any] = {"id": case_id, "text": text, "intent": intent}

            audio_b64 = payload.get("audio_b64")
            if audio_b64:
                self.audio_dir.mkdir(parents=True, exist_ok=True)
                ext = re.sub(r"[^a-z0-9]", "", str(payload.get("audio_ext") or "webm"))[:6] or "webm"
                dest = self.audio_dir / f"{case_id}.{ext}"
                dest.write_bytes(base64.b64decode(audio_b64))
                case["audio"] = f"{AUDIO_DIR}/{dest.name}"
            elif payload.get("keep_audio"):
                case["audio"] = payload["keep_audio"]

            tags = [t for t in (payload.get("tags") or slot.tags) if t]
            if tags:
                case["tags"] = list(dict.fromkeys(tags))

            extract = payload.get("extract")
            if isinstance(extract, dict) and (extract.get("sets") or extract.get("exercise")):
                case["extract"] = _clean_extract(extract)

            case["_slot"] = slot_key
            cases.append(case)
            cases.sort(key=lambda c: c.get("id") or "")
            self.write(cases)

        return {"ok": True, "id": case_id, "state": self.state()}

    def delete(self, case_id: str) -> dict[str, Any]:
        with _LOCK:
            cases = self.read()
            gone = [c for c in cases if c.get("id") == case_id]
            cases = [c for c in cases if c.get("id") != case_id]
            self.write(cases)
            for c in gone:
                if c.get("audio"):
                    p = self.root / str(c["audio"])
                    if p.exists():
                        p.unlink()
        return {"ok": True, "state": self.state()}

    def validate(self) -> dict[str, Any]:
        """Run the harness's own loader over what has been collected."""
        try:
            cases = load(self.root)
        except CaseError as exc:
            return {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "n": len(cases),
            "with_audio": sum(1 for c in cases if c.has_audio),
            "with_extraction": sum(1 for c in cases if c.has_extraction),
        }


def _clean_extract(raw: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"exercise": (raw.get("exercise") or None)}
    sets = []
    for s in raw.get("sets") or []:
        if not isinstance(s, dict):
            continue
        load_kind = s.get("load_kind") or "unknown"
        load_value = s.get("load_value")
        entry = {
            "load": {"kind": load_kind, "value": _num(load_value)},
            "reps": _int(s.get("reps")),
            "rir": _int(s.get("rir")),
            "role": s.get("role") or "working",
        }
        if entry["load"]["value"] is None and load_kind == "unknown" and entry["reps"] is None:
            continue
        sets.append(entry)
    out["sets"] = sets
    return out


def _num(v: Any) -> float | int | None:
    if v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) else f


def _int(v: Any) -> int | None:
    n = _num(v)
    return None if n is None else int(n)


# -------------------------------------------------------------- transcriber


class Transcriber:
    """Audio to text with the local audio-in model, so no key is needed.

    This writes nothing to ground truth on its own: the transcript lands in a
    text box André corrects before the case is saved.
    """

    def __init__(self, base_url: str, model: str, timeout: float = 300.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.http = httpx.Client(timeout=timeout)

    def transcribe(self, raw: bytes, ext: str) -> str:
        tmp = Path(audio_mod._CACHE) / f"collect-in.{re.sub(r'[^a-z0-9]', '', ext)[:6] or 'webm'}"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(raw)
        try:
            prepared, _ = audio_mod.prepare(tmp)
            b64 = base64.b64encode(prepared.read_bytes()).decode()
        finally:
            tmp.unlink(missing_ok=True)
        r = self.http.post(
            f"{self.base_url}/v1/chat/completions",
            json={
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content":
                     "Transcreva exatamente o que foi dito, em português do Brasil. "
                     "Não corrija a gramática, não complete palavras cortadas e não "
                     "invente pontuação. Responda só com a transcrição."},
                    {"role": "user", "content": [
                        {"type": "input_audio",
                         "input_audio": {"data": b64, "format": prepared.suffix.lstrip(".")}}]},
                ],
            },
        )
        r.raise_for_status()
        return (r.json()["choices"][0]["message"]["content"] or "").strip()


# ------------------------------------------------------------------- server


def make_handler(store: Store):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a: Any) -> None:  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj: Any, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _body(self) -> dict[str, Any]:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send(200, (STATIC / "collect.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(store.state())
            elif self.path == "/api/validate":
                self._json(store.validate())
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            try:
                if self.path == "/api/transcribe":
                    if store.transcriber is None:
                        self._json({"error": "transcription is off (--no-transcribe)"}, 400)
                        return
                    b = self._body()
                    text = store.transcriber.transcribe(
                        base64.b64decode(b["audio_b64"]), str(b.get("audio_ext") or "webm"))
                    self._json({"text": text})
                elif self.path == "/api/case":
                    self._json(store.save(self._body()))
                elif self.path == "/api/delete":
                    self._json(store.delete(str(self._body().get("id") or "")))
                else:
                    self._json({"error": "not found"}, 404)
            except Exception as exc:  # noqa: BLE001 - the page shows it
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 400)

    return Handler


def serve(
    root: Path,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    transcribe_url: str | None = "http://192.168.15.5:8080",
    transcribe_model: str = "gemma-4-E4B-it-Q4_K_M",
    open_browser: bool = True,
) -> None:
    transcriber = Transcriber(transcribe_url, transcribe_model) if transcribe_url else None
    store = Store(root, transcriber)
    httpd = ThreadingHTTPServer((host, port), make_handler(store))
    url = f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}/"
    s = store.state()
    print(f"frango-eval collect → {url}")
    print(f"  writing to {store.path}")
    print(f"  {s['n']}/{s['total']} cases, {s['n_audio']}/{s['total_audio']} with audio")
    if transcriber is None:
        print("  transcription off — type the text yourself")
    else:
        print(f"  transcribing with {transcribe_model}")
    if shutil.which("ffmpeg") is None:
        print("  !! ffmpeg not found: transcription needs it to read browser audio")
    print("  ctrl-c to stop")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
