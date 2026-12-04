"""Spectrum view: Wi-Fi channel waterfall plus optional RTL-SDR power sweeps.

The built-in radio is not an SDR.  The default source is therefore a
*channel* spectrum built from ordinary Wi-Fi scans: one vertical slice per
2.4/5 GHz channel, with the strongest AP and the number of APs on that
channel.  It is an active scan, so starting it uses the normal confirmation.

If ``rtl_power`` is installed and an RTL-SDR dongle is attached, the same
screen can show a real frequency waterfall for FM, airband, 433/868/915 MHz,
2.4 GHz or a custom range.  The SDR path is receive-only.
"""

from __future__ import annotations

import csv
import math
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from . import wifi
from .capability import tool

NOISE_FLOOR = -100.0
STRONG = -25.0
MAX_ROWS = 120

WIFI_BANDS: dict[str, tuple[int, ...]] = {
    "2.4": tuple(range(1, 15)),
    "5": (36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112,
          116, 120, 124, 128, 132, 136, 140, 144, 149, 153, 157, 161, 165),
}

SDR_PRESETS: dict[str, tuple[float, float, float]] = {
    "FM": (88_000_000, 108_000_000, 200_000),
    "AIR": (118_000_000, 137_000_000, 50_000),
    "433": (430_000_000, 440_000_000, 50_000),
    "868": (863_000_000, 870_000_000, 50_000),
    "915": (902_000_000, 928_000_000, 100_000),
    "2.4G": (2_400_000_000, 2_500_000_000, 500_000),
}


@dataclass
class SpectrumRow:
    """One time slice of a spectrum waterfall."""

    ts: float
    band: str
    bins: tuple[float, ...]
    values: tuple[float, ...]
    ticks: tuple[tuple[float, str], ...]
    peak_index: int = 0
    peak_dbm: float = NOISE_FLOOR
    meta: dict = field(default_factory=dict)

    @property
    def peak_label(self) -> str:
        if self.ticks and 0 <= self.peak_index < len(self.values):
            if self.meta.get("kind") == "wifi":
                return f"ch {self.meta.get('channels', [])[self.peak_index]}"
            return f"bin {self.peak_index + 1}"
        return "-"


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def normalise(dbm: float) -> float:
    """Map a dBm reading to 0..1 for the waterfall colour ramp."""
    return _clamp((float(dbm) - NOISE_FLOOR) / (STRONG - NOISE_FLOOR))


def _channel(value) -> int | None:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _ticks(channels: tuple[int, ...]) -> tuple[tuple[float, str], ...]:
    count = len(channels)
    if count <= 1:
        return ((0.0, str(channels[0]) if channels else ""),)
    wanted = {0, count // 4, count // 2, (3 * count) // 4, count - 1}
    return tuple((index / (count - 1), str(channels[index]))
                 for index in sorted(wanted))


def wifi_row(entries: list, band: str = "2.4") -> SpectrumRow:
    """Aggregate scan entries into one channel row."""
    channels = WIFI_BANDS.get(band, WIFI_BANDS["2.4"])
    values: list[float] = []
    counts: list[int] = []
    ssids: list[str] = []
    for channel in channels:
        found = []
        for entry in entries:
            if _channel(getattr(entry, "channel", "")) != channel:
                continue
            dbm = getattr(entry, "dbm", None)
            if dbm is None:
                signal = getattr(entry, "signal", None)
                dbm = -95.0 + (float(signal) * 0.6) if signal is not None else NOISE_FLOOR
            found.append(float(dbm))
        counts.append(len(found))
        values.append(max(found) if found else NOISE_FLOOR)
        if found:
            best = max((entry for entry in entries
                        if _channel(getattr(entry, "channel", "")) == channel),
                       key=lambda entry: getattr(entry, "dbm", -999), default=None)
            ssid = getattr(best, "ssid", "") if best is not None else ""
            if ssid:
                ssids.append(str(ssid))
    peak_index = max(range(len(values)), key=lambda index: values[index])
    strongest = max(values) if values else NOISE_FLOOR
    # A quiet channel has no APs and a low strongest reading.  Prefer a real
    # silent channel, then fall back to the least occupied one.
    quiet_candidates = [index for index, count in enumerate(counts) if count == 0]
    if not quiet_candidates:
        quiet_candidates = list(range(len(channels)))
    quiet_index = min(quiet_candidates, key=lambda index: counts[index])
    return SpectrumRow(
        ts=time.time(),
        band=f"WI-FI {band}G",
        bins=tuple(normalise(value) for value in values),
        values=tuple(values),
        ticks=_ticks(channels),
        peak_index=peak_index,
        peak_dbm=strongest,
        meta={
            "kind": "wifi",
            "channels": list(channels),
            "counts": counts,
            "aps": sum(counts),
            "ssids": ssids[:8],
            "quiet_channel": channels[quiet_index],
            "quiet_dbm": values[quiet_index],
        },
    )


def parse_rtl_power_line(line: str, preset: str = "SDR") -> SpectrumRow | None:
    """Parse one ``rtl_power`` CSV line into a waterfall row.

    ``rtl_power`` emits ``date, time, low_hz, high_hz, step_hz, samples, db...``
    with ``-`` for bins that were not sampled.  Tests use this directly, so it
    does not require a dongle.
    """
    try:
        fields = next(csv.reader([line.strip()]))
    except (StopIteration, csv.Error):
        return None
    if len(fields) < 7:
        return None
    try:
        low = float(fields[2])
        high = float(fields[3])
        step = float(fields[4])
    except (TypeError, ValueError):
        return None
    raw = []
    for value in fields[6:]:
        text = value.strip()
        if not text or text == "-":
            continue
        try:
            raw.append(float(text))
        except ValueError:
            return None
    if not raw or high <= low:
        return None
    values = tuple(raw)
    peak_index = max(range(len(values)), key=lambda index: values[index])
    mid = (low + high) / 2.0
    return SpectrumRow(
        ts=time.time(),
        band=preset,
        bins=tuple(normalise(value) for value in values),
        values=values,
        ticks=((0.0, f"{low / 1e6:.2f}"),
               (0.5, f"{mid / 1e6:.2f}"),
               (1.0, f"{high / 1e6:.2f}")),
        peak_index=peak_index,
        peak_dbm=values[peak_index],
        meta={
            "kind": "sdr",
            "low_hz": low,
            "high_hz": high,
            "step_hz": step,
            "samples": int(fields[5]) if fields[5].isdigit() else 0,
        },
    )


class WifiSpectrum:
    """Channel spectrum sourced from the normal Wi-Fi scanner."""

    def __init__(self, sim: bool = False, iface: str | None = None):
        self.sim = sim
        self.iface = iface
        self.scanner: wifi.WifiScanner | None = None
        self.error = ""
        self._started = 0.0
        self._sim_t = 0.0
        self._sim_entries = wifi.sim_scan_entries()

    def available(self) -> tuple[bool, str]:
        if self.sim:
            return True, "simulator fixtures"
        if tool("iw") is None:
            return False, "iw is not installed"
        return True, "iw scan"

    def start(self) -> tuple[bool, str]:
        ok, why = self.available()
        if not ok:
            self.error = why
            return False, why
        self.error = ""
        self._started = time.monotonic()
        if self.sim:
            return True, "simulator"
        if self.scanner is None:
            self.scanner = wifi.WifiScanner(iface=self.iface, dwell=0.5,
                                            scan_timeout=8.0)
        self.scanner.start()
        return True, f"scanning {self.scanner.iface}"

    def stop(self) -> None:
        if self.scanner is not None:
            self.scanner.stop()
            self.scanner = None
        self._started = 0.0

    def running(self) -> bool:
        if self.sim:
            return self._started > 0
        return bool(self.scanner is not None and self.scanner.elapsed() > 0)

    def sample(self, band: str = "2.4") -> SpectrumRow | None:
        if self.sim:
            return self._sim_row(band)
        if self.scanner is None:
            return None
        _revision, _cycles, entries = self.scanner.snapshot()
        row = wifi_row(entries, band)
        if self.scanner.last_error:
            row.meta["error"] = self.scanner.last_error
        return row

    def _sim_row(self, band: str) -> SpectrumRow:
        self._sim_t += 0.9
        entries = []
        for index, base in enumerate(self._sim_entries):
            if band == "5" and str(base.channel) != "36":
                continue
            if band == "2.4" and str(base.channel) == "36":
                continue
            channel = base.channel
            wobble = 4.0 * math.sin(self._sim_t * 0.8 + index)
            entries.append(wifi.ScanEntry(
                base.bssid, base.ssid, int(base.dbm + wobble), channel,
                base.freq, base.security, base.vendor, base.clients,
                self._sim_t, self._sim_t))
        if band == "2.4":
            for offset, channel in enumerate((3, 9, 13)):
                dbm = int(-80 + 14 * math.sin(self._sim_t * 0.55 + offset))
                entries.append(wifi.ScanEntry(
                    f"02:aa:bb:cc:dd:{offset:02x}", "", dbm, str(channel),
                    "", "WPA2", "", 0, self._sim_t, self._sim_t))
        return wifi_row(entries, band)


class SdrSpectrum:
    """Optional RTL-SDR power sweep via ``rtl_power``."""

    def __init__(self, sim: bool = False):
        self.sim = sim
        self.error = ""
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._latest: SpectrumRow | None = None
        self._started = 0.0
        self._sim_t = 0.0

    def available(self) -> tuple[bool, str]:
        if self.sim:
            return True, "simulator fixtures"
        if tool("rtl_power") is None:
            return False, "rtl_power is not installed"
        return True, "rtl_power"

    def start(self, preset: str = "FM") -> tuple[bool, str]:
        ok, why = self.available()
        if not ok:
            self.error = why
            return False, why
        self.stop()
        self.error = ""
        self._started = time.monotonic()
        if self.sim:
            return True, f"simulated {preset}"
        low, high, step = SDR_PRESETS.get(preset, SDR_PRESETS["FM"])
        argv = ["rtl_power", "-f", f"{low:.0f}:{high:.0f}:{step:.0f}",
                "-i", "1", "-"]
        try:
            self.proc = subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, bufsize=1)
        except OSError as exc:
            self.error = str(exc)
            return False, self.error
        self.thread = threading.Thread(target=self._read, args=(preset,),
                                       daemon=True, name="cinder-rtl-power")
        self.thread.start()
        return True, f"rtl_power {preset}"

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                except OSError:
                    pass
        if self.thread is not None:
            self.thread.join(timeout=2)
            self.thread = None
        self._started = 0.0

    def running(self) -> bool:
        if self.sim:
            return self._started > 0
        return bool(self.proc is not None and self.proc.poll() is None)

    def _read(self, preset: str) -> None:
        proc = self.proc
        if proc is None or proc.stdout is None:
            return
        try:
            for line in proc.stdout:
                row = parse_rtl_power_line(line, preset)
                if row is not None:
                    with self._lock:
                        self._latest = row
        except (OSError, ValueError):
            pass
        finally:
            code = proc.poll()
            if code not in (None, 0, -15):
                self.error = f"rtl_power exited {code}"

    def sample(self, preset: str = "FM") -> SpectrumRow | None:
        if self.sim:
            return self._sim_row(preset)
        with self._lock:
            return self._latest

    def _sim_row(self, preset: str) -> SpectrumRow:
        self._sim_t += 1.0
        low, high, step = SDR_PRESETS.get(preset, SDR_PRESETS["FM"])
        count = max(32, int((high - low) / step))
        values = []
        for index in range(count):
            value = -92.0 + 9 * math.sin(self._sim_t * 0.6 + index * 0.15)
            value += 4 * math.sin(index * 0.7)
            if abs(index - count * 0.42) < 3:
                value = -55.0 + 5 * math.sin(self._sim_t + index * 1.3)
            elif abs(index - count * 0.71) < 2:
                value = -68.0 + 4 * math.sin(self._sim_t + index)
            values.append(value)
        bins = tuple(normalise(value) for value in values)
        peak_index = max(range(len(values)), key=lambda index: values[index])
        return SpectrumRow(
            ts=time.time(), band=preset, bins=bins, values=tuple(values),
            ticks=((0.0, f"{low / 1e6:.1f}"), (0.5, f"{(low + high) / 2e6:.1f}"),
                   (1.0, f"{high / 1e6:.1f}")),
            peak_index=peak_index, peak_dbm=values[peak_index],
            meta={"kind": "sdr", "low_hz": low, "high_hz": high,
                  "step_hz": step, "samples": count})


class SpectrumSession:
    """Shared state for the Spectrum screen and its exports."""

    def __init__(self, paths=None, sim: bool = False):
        self.paths = paths
        self.sim = sim
        self.source = "wifi"
        self.band = "2.4"
        self.frozen = False
        self.error = ""
        self.rows: deque[SpectrumRow] = deque(maxlen=MAX_ROWS)
        self.wifi = WifiSpectrum(sim=sim)
        self.sdr = SdrSpectrum(sim=sim)
        self._last_sample = 0.0
        if sim:
            for _ in range(36):
                self.rows.append(self.wifi.sample("2.4"))

    def sources(self) -> list[str]:
        out = ["wifi"]
        if self.sdr.available()[0]:
            out.append("sdr")
        return out

    def set_source(self, source: str) -> bool:
        if source not in self.sources():
            self.error = self.sdr.available()[1] if source == "sdr" else "unknown source"
            return False
        self.stop()
        self.source = source
        self.band = "2.4" if source == "wifi" else "FM"
        self.rows.clear()
        return True

    def cycle_source(self) -> str:
        order = self.sources()
        index = order.index(self.source) if self.source in order else 0
        self.set_source(order[(index + 1) % len(order)])
        return self.source

    def bands(self) -> list[str]:
        return list(WIFI_BANDS) if self.source == "wifi" else list(SDR_PRESETS)

    def cycle_band(self) -> str:
        choices = self.bands()
        index = choices.index(self.band) if self.band in choices else 0
        self.band = choices[(index + 1) % len(choices)]
        self.rows.clear()
        return self.band

    def preview(self) -> SpectrumRow | None:
        """Show cached Wi-Fi channel occupancy without transmitting."""
        if self.source != "wifi":
            return None
        row = wifi_row(wifi.cached_networks(), self.band)
        row.meta["cached"] = True
        self.rows.clear()
        self.rows.append(row)
        return row

    def start(self) -> tuple[bool, str]:
        if self.source == "wifi":
            ok, why = self.wifi.start()
        else:
            ok, why = self.sdr.start(self.band)
        if ok:
            self.error = ""
        else:
            self.error = why
        return ok, why

    def stop(self) -> None:
        self.wifi.stop()
        self.sdr.stop()

    def running(self) -> bool:
        return self.wifi.running() if self.source == "wifi" else self.sdr.running()

    def sample(self, force: bool = False) -> SpectrumRow | None:
        if self.frozen and not force:
            return None
        if not self.running():
            return None
        row = (self.wifi.sample(self.band) if self.source == "wifi"
               else self.sdr.sample(self.band))
        if row is not None:
            self.rows.append(row)
            self._last_sample = time.monotonic()
        return row

    def latest(self) -> SpectrumRow | None:
        return self.rows[-1] if self.rows else None

    def status(self) -> dict:
        latest = self.latest()
        return {
            "source": self.source,
            "band": self.band,
            "running": self.running(),
            "frozen": self.frozen,
            "rows": len(self.rows),
            "peak": latest.peak_dbm if latest is not None else NOISE_FLOOR,
            "peak_label": latest.peak_label if latest is not None else "-",
            "aps": latest.meta.get("aps", 0) if latest is not None else 0,
            "quiet": (latest.meta.get("quiet_channel", "-")
                      if latest is not None else "-"),
            "error": self.error or (latest.meta.get("error", "")
                                    if latest is not None else ""),
            "sdr": self.sdr.available(),
        }

    def export(self, job) -> Path:
        if self.paths is None:
            raise RuntimeError("no data directory")
        root = Path(self.paths.data) / "spectrum"
        root.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = root / f"spectrum-{stamp}.csv"
        rows = list(self.rows)
        total = max(1, len(rows))
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["timestamp", "source", "band", "index",
                             "dbm", "normalised"])
            for row_index, row in enumerate(rows):
                for index, value in enumerate(row.values):
                    writer.writerow([f"{row.ts:.3f}", self.source, row.band,
                                     index, f"{value:.1f}",
                                     f"{row.bins[index]:.4f}"])
                if row_index % 10 == 0:
                    job.progress((row_index + 1) / total * 100.0, "exporting")
        job.log(f"+ {path}")
        job.progress(100, "done")
        return path


def available_sources() -> list[tuple[str, str]]:
    """Capability summary used by the screen/help text."""
    wifi_ok, wifi_why = WifiSpectrum(sim=False).available()
    sdr_ok, sdr_why = SdrSpectrum(sim=False).available()
    return [("Wi-Fi", (f"ready: {wifi_why}" if wifi_ok else f"unavailable: {wifi_why}")),
            ("RTL-SDR", (f"ready: {sdr_why}" if sdr_ok else f"unavailable: {sdr_why}"))]
