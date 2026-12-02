"""Infrared receive / send via the standard LIRC userspace tools.

The verified image has mode2/irsend/lircd but not ir-ctl.  Sending requires a
remote definition in /etc/lirc/lircd.conf; if none exists the action is shown
as unavailable rather than pretending to work.
"""

from __future__ import annotations

import os
from pathlib import Path

from .capability import run, tool

LIRC_CONF = Path("/etc/lirc/lircd.conf")
LIRC_CONF_D = Path("/etc/lirc/lircd.conf.d")


def devices() -> list[str]:
    return sorted(str(p) for p in Path("/dev").glob("lirc*"))


def receivers() -> list[str]:
    """Return only RX-capable LIRC nodes.

    The CardputerZero exposes two nodes: lirc0 is the GPIO IR transmitter and
    lirc1 is the receiver.  ``mode2`` on the transmitter fails with EINVAL, so
    the first node must never be assumed to be a receiver.
    """
    found: list[str] = []
    for dev in devices():
        real = Path(os.path.realpath(Path("/sys/class/lirc") / Path(dev).name))
        text = str(real).lower()
        if "transmitter" in text:
            continue
        if "receiver" in text or (real.parent / "protocols").exists():
            found.append(dev)
    return found


def remotes() -> list[str]:
    if tool("irsend") is None:
        return []
    rc, out, _ = run(["irsend", "LIST", "", ""], timeout=3)
    if rc != 0:
        return []
    rows = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "0000000000000000":
            continue
        if len(parts) >= 2:
            rows.append(parts[1])
    return sorted(set(rows))


def can_send() -> tuple[bool, str]:
    if tool("irsend") is None:
        return False, "irsend missing"
    if not devices():
        return False, "no /dev/lirc* device"
    if not LIRC_CONF.exists() and not any(LIRC_CONF_D.glob("*.conf")):
        return False, "no lircd remote database"
    if not remotes():
        return False, "lircd has no loaded remotes"
    return True, "ready"


def can_receive() -> tuple[bool, str]:
    if tool("mode2") is None:
        return False, "mode2 missing"
    if not devices():
        return False, "no /dev/lirc* device"
    if not receivers():
        return False, "no IR receiver node"
    return True, "ready"


def receive(seconds: int = 8, job=None) -> int:
    from ..jobs import stream_command
    if not can_receive()[0]:
        if job:
            job.log("!receiver unavailable: " + can_receive()[1])
        return 1
    dev = receivers()[0]
    # The stock lirc_options.conf selects the devinput driver, which expects an
    # input event node and fails on a raw /dev/lirc* node.  "default" is the
    # lirc_dev driver and reads raw pulse/space data from the receiver.
    return stream_command(
        job,
        ["timeout", str(seconds), "mode2", "-H", "default", "-d", dev],
        timeout=seconds + 3,
    )


def send(remote: str, key: str, job=None) -> int:
    from ..jobs import stream_command
    ok, why = can_send()
    if not ok:
        if job:
            job.log("!sender unavailable: " + why)
        return 1
    return stream_command(job, ["irsend", "SEND_ONCE", remote, key], timeout=6)


def lines() -> list[str]:
    out = ["# infrared"]
    devs = devices()
    out.append("devices      " + (", ".join(devs) if devs else "none"))
    rx = receivers()
    out.append("receivers    " + (", ".join(rx) if rx else "none"))
    recv_ok, recv_why = can_receive()
    send_ok, send_why = can_send()
    out.append(f"receive      {'ready' if recv_ok else 'unavailable'} ({recv_why})")
    out.append(f"send         {'ready' if send_ok else 'unavailable'} ({send_why})")
    out.append(f"lircd.conf   {'present' if LIRC_CONF.exists() else 'missing'}")
    rem = remotes()
    out += ["", "# remotes"] + (rem or ["none"])
    return out
