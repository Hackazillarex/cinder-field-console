"""GPIO and I2C inventory.

CINDER intentionally ships read-only GPIO.  Writing pins on a device that
also powers the display, keyboard and audio codec is too easy to get wrong
without a per-board map, so no write path is exposed in this release.
"""

from __future__ import annotations

from .capability import run, tool


def chips() -> list[str]:
    if tool("gpiodetect") is None:
        return []
    rc, out, _ = run(["gpiodetect"], timeout=4)
    return out.splitlines() if rc == 0 else []


def line_info() -> list[str]:
    if tool("gpioinfo") is None:
        return ["!gpioinfo is not installed"]
    rc, out, _ = run(["gpioinfo"], timeout=6)
    return out.splitlines() if rc == 0 else ["!gpioinfo failed"]


def read_line(chip: str, line: int) -> tuple[bool, str]:
    if tool("gpioget") is None:
        return False, "gpioget is not installed"
    rc, out, err = run(["gpioget", "--numeric", chip, str(line)], timeout=3)
    if rc == 0:
        return True, out.strip()
    return False, (err or out).strip()


def i2c_scan(bus: int = 1) -> list[str]:
    if tool("i2cdetect") is None:
        return ["!i2cdetect is not installed"]
    rc, out, err = run(["i2cdetect", "-y", str(bus)], timeout=8)
    return out.splitlines() if rc == 0 else ["!" + (err or out).strip()]


def lines() -> list[str]:
    out = ["# GPIO chips"]
    c = chips()
    out += c if c else ["none reported"]
    out += ["", "# note", "write access is disabled in this release", "", "# I2C bus 1"]
    out += i2c_scan(1)
    return out
