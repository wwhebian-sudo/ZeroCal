"""Lightweight audio chime generator using numpy + aplay."""

from __future__ import annotations

import io
import math
import os
import subprocess
import tempfile
import threading
import wave

import numpy as np


def _make_chime_wav(notes: list[tuple[float, float]], sample_rate: int = 22050) -> bytes:
    chunks = []
    for freq, dur in notes:
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        env = np.exp(-t * 6.0) * np.minimum(1.0, t / 0.01)
        sig = (np.sin(2 * math.pi * freq * t) * 0.45 + np.sin(4 * math.pi * freq * t) * 0.12) * env
        chunks.append((sig * 32767).astype(np.int16))
    data = np.concatenate(chunks)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(data.tobytes())
    return buf.getvalue()


_CHIME_FILES: dict[str, str] = {}


def _get_chime_path(kind: str) -> str:
    if kind in _CHIME_FILES and os.path.exists(_CHIME_FILES[kind]):
        return _CHIME_FILES[kind]
    if kind == "done":
        notes = [(523.25, 0.22), (659.25, 0.22), (783.99, 0.45)]
    elif kind == "break":
        notes = [(783.99, 0.20), (659.25, 0.35)]
    else:
        notes = [(880.0, 0.08)]
    wav_bytes = _make_chime_wav(notes)
    path = os.path.join(tempfile.gettempdir(), f"zerocal_{kind}.wav")
    with open(path, "wb") as f:
        f.write(wav_bytes)
    _CHIME_FILES[kind] = path
    return path


def play_chime(kind: str = "done", enabled: bool = True) -> None:
    if not enabled:
        return

    def _run() -> None:
        try:
            path = _get_chime_path(kind)
            subprocess.Popen(
                ["aplay", "-q", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()
