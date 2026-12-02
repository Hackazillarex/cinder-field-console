"""Camera capture.  Unavailable unless a verified capture CLI is installed."""

from __future__ import annotations

from pathlib import Path

from .capability import run, tool


def cli() -> str | None:
    for name in ("rpicam-still", "libcamera-still"):
        if tool(name):
            return name
    return None


def video_nodes() -> list[str]:
    return sorted(str(p) for p in Path("/dev").glob("video*"))


def capture(path: Path, width: int = 640, height: int = 480, timeout_s: int = 8,
            job=None) -> int:
    from ..jobs import stream_command
    exe = cli()
    if exe is None:
        if job:
            job.log("!no rpicam-still or libcamera-still in this image")
        return 127
    path.parent.mkdir(parents=True, exist_ok=True)
    return stream_command(
        job,
        [exe, "-n", "--width", str(width), "--height", str(height), "--timeout", "1500",
         "-o", str(path)],
        timeout=timeout_s + 4,
    )


def lines() -> list[str]:
    exe = cli()
    out = ["# camera"]
    out.append("capture cli  " + (exe or "unavailable"))
    out.append("video nodes  " + (", ".join(video_nodes()) or "none"))
    rc, out2, _ = run(["dmesg"], timeout=2)
    if rc == 0:
        hits = [ln for ln in out2.splitlines() if "imx219" in ln.lower()]
        out += ["", "# imx219 kernel log"] + (hits[-6:] if hits else ["no imx219 lines in dmesg"])
    return out
