"""Audio codec inventory, record and playback helpers."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from .capability import run, tool


def playback_devices() -> list[str]:
    if tool("aplay") is None:
        return []
    rc, out, _ = run(["aplay", "-l"], timeout=4)
    return out.splitlines() if rc == 0 else []


def capture_devices() -> list[str]:
    if tool("arecord") is None:
        return []
    rc, out, _ = run(["arecord", "-l"], timeout=4)
    return out.splitlines() if rc == 0 else []


def make_test_tone(path: Path, seconds: float = 1.2, freq: float = 440.0,
                   rate: int = 44100, volume: float = 0.18) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        data = bytearray()
        for i in range(frames):
            envelope = min(1.0, i / (rate * 0.02), (frames - i) / (rate * 0.05))
            sample = int(32767 * volume * envelope * math.sin(2 * math.pi * freq * i / rate))
            data += struct.pack("<h", sample)
        fh.writeframes(bytes(data))
    return path


def play(path: Path, job=None) -> int:
    from ..jobs import stream_command
    if tool("aplay") is None:
        if job:
            job.log("!aplay is not installed")
        return 127
    return stream_command(job, ["aplay", "-q", str(path)], timeout=20)


def record(path: Path, seconds: int = 5, job=None) -> int:
    from ..jobs import stream_command
    if tool("arecord") is None:
        if job:
            job.log("!arecord is not installed")
        return 127
    path.parent.mkdir(parents=True, exist_ok=True)
    return stream_command(job, ["arecord", "-q", "-f", "S16_LE", "-r", "44100", "-c", "1",
                                "-d", str(seconds), str(path)], timeout=seconds + 6)


def lines() -> list[str]:
    out = ["# playback"] + (playback_devices() or ["none"])
    out += ["", "# capture"] + (capture_devices() or ["none"])
    return out
