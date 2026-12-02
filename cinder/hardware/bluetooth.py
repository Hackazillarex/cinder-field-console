"""Bluetooth adapter and device inventory (read-only)."""

from __future__ import annotations

from dataclasses import dataclass

from .capability import run, tool


@dataclass
class BTDevice:
    address: str
    name: str

    @property
    def display(self) -> str:
        return self.name or "<unnamed>"

    @property
    def detail(self) -> str:
        return self.address


def adapter_info() -> list[str]:
    if tool("bluetoothctl") is None:
        return ["!bluetoothctl is not installed"]
    rc, out, err = run(["bluetoothctl", "show"], timeout=5)
    if rc != 0:
        return ["!bluetooth service not reachable", (err or out).strip()]
    return out.splitlines()


def paired_devices() -> list[BTDevice]:
    if tool("bluetoothctl") is None:
        return []
    rc, out, _ = run(["bluetoothctl", "devices", "Paired"], timeout=5)
    if rc != 0:
        rc, out, _ = run(["bluetoothctl", "devices"], timeout=5)
    rows = []
    for line in out.splitlines():
        parts = line.split(" ", 2)
        if len(parts) >= 3 and parts[0] == "Device":
            rows.append(BTDevice(parts[1], parts[2]))
    return rows


def scan(seconds: int = 8, job=None) -> list[BTDevice]:
    """Active BLE/classic discovery.  Caller must confirm first."""
    if tool("bluetoothctl") is None:
        return []
    seen: dict[str, BTDevice] = {}
    rc, out, _ = run(["bluetoothctl", "--timeout", str(seconds), "scan", "on"], timeout=seconds + 4)
    for line in out.splitlines():
        if "Device " in line:
            rest = line.split("Device ", 1)[1]
            parts = rest.split(" ", 1)
            if len(parts) == 2:
                seen[parts[0]] = BTDevice(parts[0], parts[1])
            if job:
                job.log(line)
    return list(seen.values())


def settings_lines() -> list[str]:
    lines = ["# adapter"] + adapter_info()
    lines += ["", "# paired devices"]
    devices = paired_devices()
    if devices:
        lines += [f"{d.address}  {d.display}" for d in devices]
    else:
        lines.append("none")
    return lines
