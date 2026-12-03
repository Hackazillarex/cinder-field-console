"""GPS-tagged RF survey for Wi-Fi, BLE and LoRa observations.

The survey records signal strength with the current GPS fix and can render an
offline heatmap on the panel or export GeoJSON/CSV for a phone or laptop.  It
uses the existing Recon scanner when available; otherwise it performs a local
Wi-Fi rescan and BLE discovery.  Starting a survey is an active action because
both of those paths transmit scan requests.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import threading
import time
from dataclasses import dataclass, asdict
from pathlib import Path

from . import bluetooth, wifi
from .capability import tool

try:
    from .wardrive import GpsReader
except Exception:  # pragma: no cover - host import edge
    GpsReader = None


@dataclass
class Sample:
    ts: float
    source: str
    key: str
    label: str
    rssi: float
    lat: float | None = None
    lon: float | None = None
    detail: str = ""


def survey_dir(paths) -> Path:
    return Path(paths.data) / "rfsurvey"


def files(paths) -> list[Path]:
    try:
        return sorted(survey_dir(paths).glob("survey-*.jsonl"), reverse=True)
    except OSError:
        return []


def _rssi_from_percent(signal: int) -> float:
    return -95.0 + max(0, min(100, signal)) * 0.6


class RfSurveySession:
    def __init__(self, paths, recon=None, lora=None, gps=None,
                 interval: float = 3.0):
        self.paths = paths
        self.recon = recon
        self.lora = lora
        self.gps = gps
        self.interval = max(1.0, min(30.0, float(interval)))
        self.samples: list[Sample] = []
        self.error = ""
        self.file: Path | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self._seen: dict[tuple[str, str], float] = {}
        self._lora_seen: set[tuple[float, str, str]] = set()
        self._fix_cache = (0.0, None)
        self._fh = None
        self.started = 0.0

    @property
    def running(self) -> bool:
        return bool(self._threads) and any(t.is_alive() for t in self._threads)

    def _fix(self):
        if self.gps is None:
            if GpsReader is None:
                return None
            self.gps = GpsReader()
        now = time.time()
        cached_at, cached = self._fix_cache
        if now - cached_at < 5.0:
            return cached
        try:
            fix = self.gps.fix()
        except Exception:
            fix = None
        self._fix_cache = (now, fix)
        return fix

    def _add(self, source: str, key: str, label: str, rssi: float,
             detail: str = "") -> None:
        if not key:
            return
        now = time.time()
        bucket = (source, key)
        if now - self._seen.get(bucket, 0.0) < 5.0:
            return
        self._seen[bucket] = now
        fix = self._fix()
        sample = Sample(
            ts=now, source=source, key=key, label=label, rssi=float(rssi),
            lat=fix.lat if fix else None, lon=fix.lon if fix else None,
            detail=detail)
        with self._lock:
            self.samples.append(sample)
            if self._fh is not None:
                self._fh.write(json.dumps(asdict(sample), separators=(",", ":"))
                               + "\n")
                self._fh.flush()

    def start(self) -> tuple[bool, str]:
        if self.running:
            return True, "already running"
        self.error = ""
        root = survey_dir(self.paths)
        try:
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            self.error = str(exc)
            return False, self.error
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.file = root / f"survey-{stamp}.jsonl"
        try:
            self._fh = self.file.open("a", encoding="utf-8")
        except OSError as exc:
            self.error = str(exc)
            return False, self.error
        self._stop.clear()
        self.started = time.time()
        self._threads = [
            threading.Thread(target=self._wifi_loop, name="cinder-survey-wifi",
                             daemon=True),
            threading.Thread(target=self._bt_loop, name="cinder-survey-bt",
                             daemon=True),
        ]
        if self.lora is not None:
            self._threads.append(threading.Thread(
                target=self._lora_loop, name="cinder-survey-lora", daemon=True))
        for thread in self._threads:
            thread.start()
        return True, str(self.file)

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=6)
        self._threads = []
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.close()
                except OSError:
                    pass
                self._fh = None
        if self.file is not None:
            self._write_summary()

    def _wifi_loop(self) -> None:
        while not self._stop.is_set():
            rows = []
            if self.recon is not None and getattr(self.recon, "running", False):
                try:
                    snapshot = self.recon.snapshot()
                    rows = list(snapshot.get("aps", []))
                except Exception as exc:
                    self.error = str(exc)
            if not rows:
                try:
                    wifi.rescan()
                    rows = wifi.cached_networks()
                except Exception as exc:
                    self.error = str(exc)
                    rows = []
            for ap in rows:
                if not getattr(ap, "bssid", ""):
                    continue
                dbm = getattr(ap, "dbm", None)
                if dbm is None:
                    dbm = _rssi_from_percent(getattr(ap, "signal", 0))
                label = getattr(ap, "ssid", "") or getattr(ap, "bssid", "")
                channel = getattr(ap, "channel", "")
                self._add("wifi", ap.bssid, label, dbm,
                          f"ch{channel} {getattr(ap, 'security', '') or 'open'}")
            self._stop.wait(max(5.0, self.interval))

    def _bt_loop(self) -> None:
        while not self._stop.is_set():
            try:
                rows = bluetooth.scan(5)
            except Exception as exc:
                self.error = str(exc)
                rows = []
            for row in rows:
                if row.rssi is None:
                    continue
                self._add("bt", row.address, row.display or row.address,
                          row.rssi, row.address_type)
            self._stop.wait(max(10.0, self.interval * 4))

    def _lora_loop(self) -> None:
        while not self._stop.is_set():
            try:
                messages = list(getattr(self.lora, "messages", []))
            except Exception:
                messages = []
            for message in messages[-40:]:
                key = (message.ts, message.source, message.text[:20])
                if key in self._lora_seen or not message.rssi:
                    continue
                self._lora_seen.add(key)
                self._add("lora", message.source, message.source,
                          message.rssi, message.kind)
            if len(self._lora_seen) > 400:
                self._lora_seen = set(list(self._lora_seen)[-200:])
            self._stop.wait(max(2.0, self.interval))

    def _write_summary(self) -> None:
        if self.file is None:
            return
        summary = self.file.with_suffix(".json")
        try:
            summary.write_text(json.dumps(self.status(), indent=2) + "\n",
                               encoding="utf-8")
        except OSError:
            pass

    def source_counts(self) -> dict[str, int]:
        with self._lock:
            result: dict[str, int] = {}
            for sample in self.samples:
                result[sample.source] = result.get(sample.source, 0) + 1
            return result

    def unique_counts(self) -> dict[str, int]:
        with self._lock:
            result: dict[str, set[str]] = {}
            for sample in self.samples:
                result.setdefault(sample.source, set()).add(sample.key)
            return {key: len(values) for key, values in result.items()}

    def channel_counts(self) -> dict[str, int]:
        with self._lock:
            result: dict[str, int] = {}
            for sample in self.samples:
                if sample.source != "wifi":
                    continue
                channel = sample.detail.split()[0] if sample.detail else "?"
                result[channel] = result.get(channel, 0) + 1
            return result

    def status(self) -> dict:
        with self._lock:
            count = len(self.samples)
            fixes = sum(1 for sample in self.samples if sample.lat is not None)
            strongest = max((sample.rssi for sample in self.samples), default=0)
            weakest = min((sample.rssi for sample in self.samples), default=0)
        elapsed = int(time.time() - self.started) if self.started else 0
        return {
            "running": self.running,
            "file": self.file.name if self.file else "",
            "samples": count,
            "gps": fixes,
            "sources": self.source_counts(),
            "unique": self.unique_counts(),
            "strongest": strongest,
            "weakest": weakest,
            "elapsed": elapsed,
            "error": self.error,
        }

    def heatmap(self, width: int = 74, height: int = 38) -> list[tuple[int, int, float]]:
        """Return (x, y, intensity 0..1) cells for samples with GPS."""
        with self._lock:
            rows = [sample for sample in self.samples if sample.lat is not None]
        if not rows:
            return []
        lats = [sample.lat for sample in rows]
        lons = [sample.lon for sample in rows]
        min_lat, max_lat = min(lats), max(lats)
        min_lon, max_lon = min(lons), max(lons)
        if max_lat == min_lat:
            max_lat += 0.0001
        if max_lon == min_lon:
            max_lon += 0.0001
        cells: dict[tuple[int, int], list[float]] = {}
        for sample in rows:
            x = int((sample.lon - min_lon) / (max_lon - min_lon) * (width - 1))
            y = int((max_lat - sample.lat) / (max_lat - min_lat) * (height - 1))
            x = max(0, min(width - 1, x))
            y = max(0, min(height - 1, y))
            cells.setdefault((x, y), []).append(sample.rssi)
        result = []
        for (x, y), values in cells.items():
            rssi = sum(values) / len(values)
            intensity = max(0.0, min(1.0, (rssi + 100) / 60))
            result.append((x, y, intensity))
        return result

    def export(self, job=None) -> list[Path]:
        if self.file is None:
            return []
        rows = list(self.samples)
        base = self.file.with_suffix("")
        csv_path = base.with_suffix(".csv")
        geo_path = base.with_suffix(".geojson")
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["timestamp", "source", "key", "label", "rssi",
                             "lat", "lon", "detail"])
            for sample in rows:
                writer.writerow([dt.datetime.fromtimestamp(sample.ts).isoformat(),
                                 sample.source, sample.key, sample.label,
                                 f"{sample.rssi:.1f}",
                                 "" if sample.lat is None else f"{sample.lat:.8f}",
                                 "" if sample.lon is None else f"{sample.lon:.8f}",
                                 sample.detail])
        features = []
        for sample in rows:
            if sample.lat is None:
                continue
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point",
                             "coordinates": [sample.lon, sample.lat]},
                "properties": {"source": sample.source, "key": sample.key,
                               "label": sample.label, "rssi": sample.rssi,
                               "detail": sample.detail,
                               "time": dt.datetime.fromtimestamp(sample.ts).isoformat()},
            })
        geo_path.write_text(json.dumps({"type": "FeatureCollection",
                                        "features": features}, indent=2) + "\n",
                            encoding="utf-8")
        if job:
            job.log(f"+ CSV {csv_path}")
            job.log(f"+ GeoJSON {geo_path} ({len(features)} points)")
        return [csv_path, geo_path]

    def lines(self) -> list[str]:
        status = self.status()
        out = ["# RF survey", ""]
        for key in ("running", "file", "samples", "gps", "strongest",
                    "weakest", "elapsed", "error"):
            out.append(f"{key:<10} {status[key]}")
        out += ["", "# sources"]
        for source, count in sorted(status["sources"].items()):
            unique = status["unique"].get(source, 0)
            out.append(f"{source:<10} {count:>5} samples  {unique:>3} unique")
        out += ["", "# channels"]
        for channel, count in sorted(self.channel_counts().items()):
            out.append(f"{channel:<10} {count}")
        out += ["", "Wi-Fi/BLE scanning is active and confirmed.",
                "GPS is optional; samples without a fix are counted",
                "but are not placed on the heatmap."]
        return out


def sim_samples() -> list[Sample]:
    now = time.time()
    return [
        Sample(now, "wifi", "02:11:22:33:44:55", "FIELD-LAB", -42,
               40.1000, -75.2000, "ch6 WPA2"),
        Sample(now, "wifi", "02:aa:bb:cc:dd:ee", "cinder-demo", -61,
               40.1005, -75.1995, "ch11 WPA2"),
        Sample(now, "bt", "02:11:22:33:44:66", "SIM tag", -55,
               40.1002, -75.1998, "LE Random"),
        Sample(now, "lora", "N0CALL-7", "N0CALL-7", -88,
               40.1003, -75.2001, "aprs"),
    ]


def capability() -> tuple[str, str]:
    if not wifi.interfaces():
        return "unavailable", "no Wi-Fi interface"
    if not tool("nmcli") and not tool("iw"):
        return "unavailable", "nmcli/iw missing"
    return "unverified", "Wi-Fi + BLE + GPS survey"
