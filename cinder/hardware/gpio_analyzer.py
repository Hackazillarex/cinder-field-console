"""Read-only GPIO logic monitor and I2C inventory helpers.

A real logic analyzer needs microsecond sampling.  This module is deliberately
honest about the limits of a Linux userspace loop: it polls ``gpioget`` and is
useful for buttons, relays, slow sensors and bus-idle checks, not for decoding
a 115200-baud UART.  Nothing here writes a pin.
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass

from .capability import run, tool

DEFAULT_CHIP = "gpiochip0"
DEFAULT_LINE = 17
DEFAULT_INTERVAL = 0.03

#: Common I2C addresses on the CardputerZero and typical breakouts.
I2C_NAMES = {
    0x1D: "ADXL345 accelerometer",
    0x3C: "SSD1306 OLED",
    0x3D: "SSD1306 OLED",
    0x43: "PI4IOE5V6408 expander",
    0x48: "ADS1115 ADC",
    0x50: "EEPROM",
    0x51: "EEPROM",
    0x57: "EEPROM",
    0x68: "RTC RX8130 / MPU-6050",
    0x69: "IMU / power monitor",
    0x76: "BME280 / BME680",
    0x77: "BME280 / BMP180",
    0x40: "INA219 / sensor",
}


def available(sim: bool = False) -> tuple[bool, str]:
    if sim:
        return True, "simulator fixtures"
    if tool("gpioget") is None:
        return False, "gpioget is not installed"
    return True, "gpioget"


@dataclass
class PinStatus:
    chip: str
    line: int
    value: int | None
    transitions: int
    hz: float
    duty: float
    samples: int
    elapsed: float
    error: str = ""


class PinMonitor:
    """Poll one GPIO line and expose a short live trace."""

    def __init__(self, chip: str = DEFAULT_CHIP, line: int = DEFAULT_LINE,
                 interval: float = DEFAULT_INTERVAL, sim: bool = False,
                 reader=None):
        self.chip = chip
        self.line = line
        self.interval = max(0.01, float(interval))
        self.sim = sim
        self.reader = reader or self._read_gpio
        self.samples: deque[tuple[float, int]] = deque(maxlen=900)
        self.edges: deque[float] = deque(maxlen=400)
        self.error = ""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last: int | None = None
        self._started = 0.0
        self._sim_phase = 0

    def _read_gpio(self) -> int:
        rc, out, err = run(["gpioget", self.chip, str(self.line)], timeout=2)
        if rc != 0:
            raise RuntimeError((err or out).strip() or f"gpioget exit {rc}")
        text = out.strip().splitlines()
        if not text:
            raise RuntimeError("gpioget returned no value")
        return 1 if text[-1].strip().endswith("1") else 0

    def _sim_value(self) -> int:
        self._sim_phase += 1
        return 1 if (self._sim_phase // 7) % 2 else 0

    def start(self) -> tuple[bool, str]:
        ok, why = available(self.sim)
        if not ok:
            self.error = why
            return False, why
        if self._thread is not None and self._thread.is_alive():
            return True, "already running"
        self.reset()
        self._stop.clear()
        self._started = time.monotonic()
        target = self._loop
        self._thread = threading.Thread(target=target, daemon=True,
                                        name="cinder-gpio-monitor")
        self._thread.start()
        return True, f"polling {self.chip} line {self.line}"

    def running(self) -> bool:
        return bool(self._thread is not None and self._thread.is_alive())

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        self._started = 0.0

    def reset(self) -> None:
        self.samples.clear()
        self.edges.clear()
        self._last = None
        self.error = ""

    def _loop(self) -> None:
        while not self._stop.is_set():
            now = time.monotonic()
            try:
                value = self._sim_value() if self.sim else int(self.reader())
            except (OSError, RuntimeError, ValueError) as exc:
                self.error = str(exc)[:120]
                self._stop.wait(max(0.5, self.interval * 4))
                continue
            self.record(now, value)
            self._stop.wait(self.interval)

    def record(self, now: float, value: int) -> None:
        value = 1 if value else 0
        self.samples.append((now, value))
        if self._last is not None and value != self._last:
            self.edges.append(now)
        self._last = value

    def status(self) -> PinStatus:
        values = [value for _ts, value in self.samples]
        elapsed = (max(0.0, self.samples[-1][0] - self.samples[0][0])
                   if len(self.samples) > 1 else 0.0)
        edges = list(self.edges)
        hz = 0.0
        if len(edges) > 1 and edges[-1] > edges[0]:
            hz = (len(edges) - 1) / (edges[-1] - edges[0])
        duty = (sum(values) / len(values)) if values else 0.0
        return PinStatus(
            chip=self.chip,
            line=self.line,
            value=values[-1] if values else None,
            transitions=len(edges),
            hz=hz,
            duty=duty,
            samples=len(values),
            elapsed=elapsed,
            error=self.error,
        )

    def trace(self, width: int, window: float = 4.0) -> list[tuple[float, int]]:
        if not self.samples:
            return []
        end = self.samples[-1][0]
        start = end - max(0.5, window)
        rows = [(ts, value) for ts, value in self.samples if ts >= start]
        if len(rows) <= width:
            return rows
        step = len(rows) / width
        return [rows[min(len(rows) - 1, int(index * step))]
                for index in range(width)]


def parse_i2cdetect(text: str) -> list[tuple[int, str]]:
    """Parse ``i2cdetect -y <bus>`` output into ``(address, status)`` rows."""
    rows: list[tuple[int, str]] = []
    for line in text.splitlines():
        match = re.match(r"^([0-9a-fA-F]{2}):\s+(.*)$", line.strip())
        if match is None:
            continue
        base = int(match.group(1), 16)
        for column, token in enumerate(match.group(2).split()):
            token = token.strip()
            if token in ("--", "00"):
                continue
            if token.upper() == "UU":
                rows.append((base + column, "in use"))
                continue
            try:
                address = int(token, 16)
            except ValueError:
                continue
            rows.append((address, I2C_NAMES.get(address, "unknown")))
    return rows


def i2c_scan(bus: int = 1) -> tuple[list[tuple[int, str]], str]:
    if tool("i2cdetect") is None:
        return [], "i2cdetect is not installed"
    rc, out, err = run(["i2cdetect", "-y", str(bus)], timeout=10)
    if rc != 0:
        return [], (err or out).strip() or f"i2cdetect exit {rc}"
    return parse_i2cdetect(out), ""
