"""Minimal raw evdev reader for the CardputerZero keyboard.

python3-evdev is not installed on the verified image, so this module speaks
the kernel ABI directly.  It locates the TCA8418 by EVIOCGNAME, falls back to
the first keyboard-like device, and never raises to the UI.
"""

from __future__ import annotations

import errno
import fcntl
import os
import select
import struct
import time
from pathlib import Path

from .keys import (
    KeyEvent,
    SYM_BUTTON_SCAN,
    SymLayer,
    char_for,
    key_name,
    symbol_for_scan,
)

EV_SYN = 0
EV_KEY = 1
EV_MSC = 4
MSC_SCAN = 4
KEY_A = 30
KEY_ENTER = 28
KEY_ESC = 1
KEY_LEFTSHIFT = 42
KEY_RIGHTSHIFT = 54
KEY_LEFTCTRL = 29
KEY_LEFTALT = 56
KEY_CAPSLOCK = 58
KEY_SYM = 383

EVIOCGNAME_LEN = 256


def _ioc_read(kind: int, nr: int, size: int) -> int:
    return (2 << 30) | (size << 16) | (kind << 8) | nr


def _eviocgname(length: int = EVIOCGNAME_LEN) -> int:
    return _ioc_read(ord("E"), 0x06, length)


def _eviocgbit(ev: int, length: int) -> int:
    return _ioc_read(ord("E"), 0x20 + ev, length)


EVIOCGNAME = _eviocgname()
EVIOCGBIT_KEY = _eviocgbit(EV_KEY, 96)

_EVENT = struct.Struct("llHHi")


def _ioctl_name(fd: int) -> str:
    buf = bytearray(256)
    try:
        fcntl.ioctl(fd, EVIOCGNAME, buf)
    except OSError:
        return ""
    return buf.split(b"\0", 1)[0].decode("utf-8", "replace")


def _has_keys(fd: int, codes: tuple[int, ...]) -> bool:
    # EVIOCGBIT(EV_KEY, 96) -> 96 bytes of key bits.
    buf = bytearray(96)
    try:
        fcntl.ioctl(fd, EVIOCGBIT_KEY, buf, True)
    except OSError:
        return False
    for code in codes:
        if code // 8 < len(buf) and (buf[code // 8] >> (code % 8)) & 1:
            continue
        return False
    return True


class EvdevKeyboard:
    def __init__(self, node: str | None = None):
        self.fd: int | None = None
        self.node = node
        self.name = ""
        self.shift = False
        self.ctrl = False
        self.alt = False
        self.caps = False
        self.sym = SymLayer()
        self._scan = -1
        self._open()

    @property
    def sym_active(self) -> bool:
        return self.sym.active

    @property
    def sym_locked(self) -> bool:
        return self.sym.locked

    def _open(self) -> None:
        candidates = [Path(self.node)] if self.node else sorted(Path("/dev/input").glob("event*"))
        named: list[tuple[Path, str]] = []
        for path in candidates:
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            name = _ioctl_name(fd)
            if "tca8418" in name.lower() or "cardputer" in name.lower() or "m5stack" in name.lower():
                self.fd = fd
                self.node = str(path)
                self.name = name
                return
            if _has_keys(fd, (KEY_A, KEY_ENTER, KEY_ESC)):
                named.append((path, name))
            os.close(fd)
        if named:
            path, name = named[0]
            self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            self.node = str(path)
            self.name = name

    @property
    def available(self) -> bool:
        return self.fd is not None

    def reconnect(self) -> bool:
        if self.fd is not None:
            return True
        self._open()
        return self.fd is not None

    def poll(self, timeout: float = 0.2) -> list[KeyEvent]:
        if self.fd is None and not self.reconnect():
            time.sleep(min(timeout, 0.2))
            return []
        assert self.fd is not None
        try:
            ready, _, _ = select.select([self.fd], [], [], timeout)
        except OSError:
            return []
        if not ready:
            return []
        events: list[KeyEvent] = []
        while True:
            try:
                data = os.read(self.fd, _EVENT.size * 32)
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    break
                if exc.errno == errno.ENODEV:
                    os.close(self.fd)
                    self.fd = None
                break
            if not data:
                break
            for offset in range(0, len(data) - _EVENT.size + 1, _EVENT.size):
                _sec, _usec, etype, code, value = _EVENT.unpack_from(data, offset)
                if etype == EV_MSC:
                    if code == MSC_SCAN:
                        self._scan = value
                    continue
                if etype != EV_KEY:
                    continue
                scan = self._scan
                self._scan = -1
                if scan == SYM_BUTTON_SCAN or code == KEY_SYM:
                    self.sym.handle(value, time.monotonic())
                    continue
                if code == KEY_LEFTSHIFT or code == KEY_RIGHTSHIFT:
                    self.shift = value != 0
                    continue
                if code == KEY_LEFTCTRL:
                    self.ctrl = value != 0
                    continue
                if code == KEY_LEFTALT:
                    self.alt = value != 0
                    continue
                if code == KEY_CAPSLOCK:
                    if value == 1:
                        self.caps = not self.caps
                    continue
                if value == 0:
                    self.sym.consume_on_release()
                    continue
                if self.sym.active:
                    symbol = symbol_for_scan(scan)
                    if symbol:
                        events.append(KeyEvent(
                            key=f"sym:{symbol}",
                            ch=symbol,
                            shift=self.shift ^ self.caps,
                            ctrl=self.ctrl,
                            alt=self.alt,
                            repeat=(value == 2),
                            raw=code,
                            scan=scan,
                        ))
                        continue
                name = key_name(code)
                events.append(KeyEvent(
                    key=name,
                    ch=char_for(name, self.shift ^ self.caps),
                    shift=self.shift,
                    ctrl=self.ctrl,
                    alt=self.alt,
                    repeat=(value == 2),
                    raw=code,
                    scan=scan,
                ))
        return events

    def close(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
