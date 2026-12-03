"""Infrared receive / send.

The CardputerZero exposes two LIRC nodes: ``/dev/lirc0`` is the
``gpio-ir-tx`` transmitter and ``/dev/lirc1`` is the receiver.  The
transmitter accepts raw pulse/space timings directly, so CINDER can send a
universal-remote key without lircd or a per-remote lircd.conf.  The legacy
``irsend`` path is kept as a fallback when direct raw sending is unavailable.

The bundled database is generated from irdb and contains NEC/NECx, Sony SIRC,
RC5 and JVC television remotes.  Raw receive still uses ``mode2`` passively.
"""

from __future__ import annotations

import fcntl
import json
import os
import struct
from pathlib import Path

from .capability import run, tool

LIRC_CONF = Path("/etc/lirc/lircd.conf")
LIRC_CONF_D = Path("/etc/lirc/lircd.conf.d")
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "ir_remotes.json"

# linux/lirc.h
LIRC_MODE_PULSE = 0x00000002
LIRC_GET_FEATURES = 0x80046900
LIRC_SET_SEND_MODE = 0x40046911
LIRC_SET_SEND_CARRIER = 0x40046913
LIRC_SET_SEND_DUTY_CYCLE = 0x40046915

NEC_LEADER = (9000, 4500)
NEC_BIT = (560, 560)
NEC_ONE = (560, 1690)
SONY_LEADER = (2400, 600)
SONY_BIT = 600
JVC_LEADER = (8400, 4200)
JVC_BIT = (525, 525)
JVC_ONE = (525, 1575)
RC5_HALF = 889


# ---------------------------------------------------------------------------
# database


_DB_CACHE: dict | None = None
_DB_MTIME: float | None = None


def load_database() -> dict:
    global _DB_CACHE, _DB_MTIME
    try:
        mtime = DB_PATH.stat().st_mtime
    except OSError:
        mtime = None
    if _DB_CACHE is not None and mtime == _DB_MTIME:
        return _DB_CACHE
    try:
        data = json.loads(DB_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"brands": {}}
    brands = data.get("brands") if isinstance(data, dict) else None
    if not isinstance(brands, dict):
        brands = {}
    _DB_CACHE = {"source": data.get("source", ""), "brands": brands}
    _DB_MTIME = mtime
    return _DB_CACHE


def brands() -> list[str]:
    return sorted(load_database()["brands"], key=lambda name: name.lower())


def remote(brand: str) -> dict | None:
    table = load_database()["brands"]
    for name, entry in table.items():
        if name.lower() == brand.lower():
            return entry
    return None


def functions(brand: str) -> dict[str, int]:
    entry = remote(brand)
    if not entry:
        return {}
    value = entry.get("functions")
    return value if isinstance(value, dict) else {}


def pretty_key(key: str) -> str:
    names = {
        "power": "Power", "vol_up": "Vol +", "vol_down": "Vol -",
        "ch_up": "Ch +", "ch_down": "Ch -", "mute": "Mute",
        "input": "Input", "menu": "Menu", "up": "Up", "down": "Down",
        "left": "Left", "right": "Right", "ok": "OK", "back": "Back",
        "exit": "Exit", "guide": "Guide", "info": "Info", "home": "Home",
        "play": "Play", "pause": "Pause", "stop": "Stop",
        "rewind": "Rewind", "forward": "Forward",
    }
    return names.get(key, key.upper() if len(key) == 1 else key.title())


def remote_summary(brand: str) -> str:
    entry = remote(brand)
    if not entry:
        return "no remote"
    return (f"{entry.get('protocol', '?')} {entry.get('device_id', '?')}/"
            f"{entry.get('subdevice', '-')} · {len(functions(brand))} keys")


# ---------------------------------------------------------------------------
# raw protocol encoders


def _bits(value: int, count: int) -> list[int]:
    return [(value >> index) & 1 for index in range(count)]


def encode_nec(device: int, subdevice: int, function: int,
               extended: bool = False) -> list[int]:
    device &= 0xFF
    function &= 0xFF
    if extended and subdevice is not None and subdevice >= 0:
        subdevice &= 0xFF
        payload = [device, subdevice, function, (~function) & 0xFF]
    else:
        payload = [device, (~device) & 0xFF, function, (~function) & 0xFF]
    frame = list(NEC_LEADER)
    for byte in payload:
        for bit in _bits(byte, 8):
            mark, space = NEC_ONE if bit else NEC_BIT
            frame += [mark, space]
    frame.append(560)
    return frame


def encode_sony(protocol: str, device: int, subdevice: int,
                function: int) -> list[int]:
    command = function & 0x7F
    device &= 0xFF
    frame = list(SONY_LEADER)
    bits = _bits(command, 7)
    if protocol == "Sony12":
        bits += _bits(device, 5)
    elif protocol == "Sony15":
        bits += _bits(device, 8)
    else:  # Sony20: 7 command + 5 device + 8 subdevice
        bits += _bits(device, 5)
        bits += _bits(max(0, subdevice) & 0xFF, 8)
    for bit in bits:
        frame += [SONY_BIT, 1200 if bit else SONY_BIT]
    frame.append(SONY_BIT)
    return frame


def _manchester(bits: list[int], half: int) -> list[int]:
    """Manchester-code RC5 bits the same way as the Linux kernel encoder.

    The leader pulse covers the first start bit; ``bits[1:]`` are the 13
    remaining bits.  A logical 1 is space+mark and a 0 is mark+space, with
    adjacent equal halves merged into 1778 us runs.
    """
    events: list[list[int]] = [[1, half]]
    for bit in bits[1:]:
        need = 0 if bit else 1
        if events[-1][0] == need:
            events[-1][1] += half
        else:
            events.append([need, half])
        events.append([1 - need, half])
    if events[-1][0] == 0:
        events.append([1, half])
    return [duration for _, duration in events]


def encode_rc5(device: int, function: int, toggle: int = 0) -> list[int]:
    device &= 0x1F
    function &= 0x3F
    bits = [1, 1, toggle & 1]
    bits += _bits(device, 5)[::-1]
    bits += _bits(function, 6)[::-1]
    return _manchester(bits, RC5_HALF)


def encode_jvc(device: int, function: int) -> list[int]:
    device &= 0xFF
    function &= 0xFF
    frame = list(JVC_LEADER)
    for byte in (device, function):
        for bit in _bits(byte, 8):
            mark, space = JVC_ONE if bit else JVC_BIT
            frame += [mark, space]
    frame.append(JVC_BIT[0])
    return frame


def encode(entry: dict, key: str) -> tuple[list[int], int, str]:
    funcs = entry.get("functions") or {}
    if key not in funcs:
        raise KeyError(key)
    protocol = str(entry.get("protocol") or "")
    device = int(entry.get("device_id") or 0)
    subdevice = int(entry.get("subdevice") or -1)
    function = int(funcs[key])
    if protocol in ("NEC", "NEC1", "NEC2"):
        return encode_nec(device, subdevice, function, False), 38000, protocol
    if protocol in ("NECx1", "NECx2"):
        return encode_nec(device, subdevice, function, True), 38000, protocol
    if protocol in ("Sony12", "Sony15", "Sony20"):
        return (encode_sony(protocol, device, subdevice, function), 40000,
                protocol)
    if protocol == "RC5":
        return encode_rc5(device, function), 36000, protocol
    if protocol == "JVC":
        return encode_jvc(device, function), 38000, protocol
    raise ValueError(f"unsupported IR protocol: {protocol}")


# ---------------------------------------------------------------------------
# direct gpio-ir-tx send


def devices() -> list[str]:
    return sorted(str(p) for p in Path("/dev").glob("lirc*"))


def _transmitter() -> str | None:
    for dev in devices():
        real = Path(os.path.realpath(Path("/sys/class/lirc") / Path(dev).name))
        text = str(real).lower()
        if "transmitter" in text or "ir-tx" in text:
            return dev
    return "/dev/lirc0" if Path("/dev/lirc0").exists() else None


def receivers() -> list[str]:
    """Return only RX-capable LIRC nodes.

    ``lirc0`` is the GPIO IR transmitter, so ``mode2`` on it fails with
    EINVAL.  The receiver is normally ``lirc1``.
    """
    found: list[str] = []
    for dev in devices():
        real = Path(os.path.realpath(Path("/sys/class/lirc") / Path(dev).name))
        text = str(real).lower()
        if "transmitter" in text or "ir-tx" in text:
            continue
        if "receiver" in text or (real.parent / "protocols").exists():
            found.append(dev)
    return found


def _ioctl_u32(fd: int, request: int, value: int) -> None:
    fcntl.ioctl(fd, request, struct.pack("I", value))


def raw_send_supported() -> tuple[bool, str]:
    dev = _transmitter()
    if dev is None:
        return False, "no IR transmitter"
    try:
        fd = os.open(dev, os.O_RDWR)
    except OSError as exc:
        return False, f"{dev}: {exc.strerror or exc}"
    try:
        features = bytearray(4)
        fcntl.ioctl(fd, LIRC_GET_FEATURES, features, True)
        mask = struct.unpack("I", features)[0]
        if not (mask & LIRC_MODE_PULSE):
            return False, "transmitter has no pulse mode"
    except OSError as exc:
        return False, f"{dev}: {exc.strerror or exc}"
    finally:
        os.close(fd)
    return True, f"raw pulse via {dev}"


def send_raw(durations: list[int], carrier: int = 38000) -> None:
    """Send alternating mark/space microseconds, ending on a mark."""
    if not durations or len(durations) % 2 == 0:
        raise ValueError("raw IR frame must contain an odd number of durations")
    if any(value <= 0 or value > 0x7FFFFFFF for value in durations):
        raise ValueError("invalid raw IR duration")
    dev = _transmitter()
    if dev is None:
        raise OSError("no IR transmitter")
    fd = os.open(dev, os.O_RDWR)
    try:
        _ioctl_u32(fd, LIRC_SET_SEND_MODE, LIRC_MODE_PULSE)
        _ioctl_u32(fd, LIRC_SET_SEND_CARRIER, int(carrier))
        try:
            _ioctl_u32(fd, LIRC_SET_SEND_DUTY_CYCLE, 50)
        except OSError:
            pass
        data = struct.pack("%dI" % len(durations), *durations)
        written = os.write(fd, data)
        if written != len(data):
            raise OSError(f"short IR write ({written}/{len(data)})")
    finally:
        os.close(fd)


def can_send() -> tuple[bool, str]:
    ok, why = raw_send_supported()
    if ok:
        return True, why
    if tool("irsend") is None:
        return False, why
    if not devices():
        return False, "no /dev/lirc* device"
    if not LIRC_CONF.exists() and not any(LIRC_CONF_D.glob("*.conf")):
        return False, "no lircd remote database"
    if not remotes():
        return False, "lircd has no loaded remotes"
    return True, "lircd remotes"


def remote_send(brand: str, key: str, job=None) -> int:
    entry = remote(brand)
    if entry is None:
        if job:
            job.log(f"!unknown IR remote: {brand}")
        return 1
    try:
        frame, carrier, protocol = encode(entry, key)
    except (KeyError, ValueError) as exc:
        if job:
            job.log(f"!IR encode failed: {exc}")
        return 1
    if job:
        job.log(f"$ {brand} / {key}  {protocol}  {carrier} Hz  "
                f"{len(frame)} edges")
    try:
        send_raw(frame, carrier)
    except (OSError, ValueError) as exc:
        if job:
            job.log(f"!IR send failed: {exc}")
        return 1
    if job:
        job.log("+ sent")
    return 0


# ---------------------------------------------------------------------------
# legacy lircd helpers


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


def send(remote_name: str, key: str, job=None) -> int:
    from ..jobs import stream_command
    ok, why = can_send()
    if not ok:
        if job:
            job.log("!sender unavailable: " + why)
        return 1
    if raw_send_supported()[0] and remote(remote_name) is not None:
        return remote_send(remote_name, key, job)
    return stream_command(job, ["irsend", "SEND_ONCE", remote_name, key],
                          timeout=6)


def lines() -> list[str]:
    out = ["# infrared"]
    devs = devices()
    out.append("devices      " + (", ".join(devs) if devs else "none"))
    rx = receivers()
    out.append("receivers    " + (", ".join(rx) if rx else "none"))
    raw_ok, raw_why = raw_send_supported()
    out.append(f"raw send     {'ready' if raw_ok else 'unavailable'} ({raw_why})")
    recv_ok, recv_why = can_receive()
    out.append(f"receive      {'ready' if recv_ok else 'unavailable'} ({recv_why})")
    send_ok, send_why = can_send()
    out.append(f"send         {'ready' if send_ok else 'unavailable'} ({send_why})")
    out.append(f"lircd.conf   {'present' if LIRC_CONF.exists() else 'missing'}")
    database = load_database()
    out.append(f"remote db    {len(database['brands'])} brands")
    out.append("")
    out.append("# universal remotes")
    for name in brands()[:60]:
        out.append(f"{name:<22} {remote_summary(name)}")
    return out
