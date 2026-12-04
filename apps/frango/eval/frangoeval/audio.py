"""Getting a voice note into a shape llama-server will accept.

Measured on pharos (build b11804): an OGG/Opus file -- which is exactly what
Telegram delivers -- is rejected with `Failed to load image or audio file`.
The same utterance as 16 kHz mono WAV is read correctly. So the ffmpeg hop
that #7 established for the ASR path is **not optional on the one-hop path
either**: it is a hard requirement of the audio-in models, and any comparison
between the two shapes has to pay it on both sides or it is measuring the
conversion rather than the model.

The conversion is timed and reported separately, so it never hides inside a
model's latency.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

#: Formats llama-server's multimodal loader accepts directly.
NATIVE = {".wav", ".mp3", ".flac"}

_CACHE = Path(tempfile.gettempdir()) / "frango-eval-audio"


class ConversionError(RuntimeError):
    pass


def prepare(path: Path, *, sample_rate: int = 16_000) -> tuple[Path, float]:
    """`path` in a format the server reads, plus the milliseconds it cost.

    A file already in a native format is returned untouched at zero cost.
    """
    if path.suffix.lower() in NATIVE:
        return path, 0.0
    if shutil.which("ffmpeg") is None:
        raise ConversionError(
            f"{path.name} is {path.suffix}, which llama-server cannot load, and ffmpeg "
            "is not installed to convert it."
        )
    _CACHE.mkdir(parents=True, exist_ok=True)
    stat = path.stat()
    key = hashlib.sha256(f"{path.resolve()}:{stat.st_mtime_ns}:{sample_rate}".encode()).hexdigest()[:16]
    out = _CACHE / f"{key}.wav"
    if out.exists():
        return out, 0.0
    started = time.perf_counter()
    proc = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(path),
         "-ar", str(sample_rate), "-ac", "1", str(out)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not out.exists():
        raise ConversionError(f"ffmpeg failed on {path.name}: {proc.stderr.strip()[:300]}")
    return out, (time.perf_counter() - started) * 1000
