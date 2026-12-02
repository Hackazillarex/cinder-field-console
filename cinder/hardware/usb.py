"""USB bus and serial port inventory (read-only)."""

from __future__ import annotations

from pathlib import Path

from .capability import run, tool


def devices() -> list[str]:
    if tool("lsusb") is None:
        return ["!lsusb is not installed"]
    rc, out, _ = run(["lsusb"], timeout=4)
    return out.splitlines() if rc == 0 else ["!lsusb failed"]


def serial_ports() -> list[str]:
    ports = []
    for pattern in ("ttyACM*", "ttyUSB*", "ttyAMA*", "ttyS*"):
        for path in sorted(Path("/dev").glob(pattern)):
            if path.name in ("ttyS0",):
                continue
            ports.append(str(path))
    return ports


def block_devices() -> list[str]:
    if tool("lsblk") is None:
        return ["!lsblk is not installed"]
    rc, out, _ = run(["lsblk", "-o", "NAME,SIZE,TYPE,MOUNTPOINT,LABEL"], timeout=5)
    return out.splitlines() if rc == 0 else ["!lsblk failed"]


def lines() -> list[str]:
    out = ["# USB devices"] + devices() + ["", "# serial ports"]
    ports = serial_ports()
    out += ports if ports else ["none"]
    out += ["", "# block devices"] + block_devices()
    return out
