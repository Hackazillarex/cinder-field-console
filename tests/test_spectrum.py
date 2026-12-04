"""Spectrum aggregation, RTL-SDR parsing and session tests."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from cinder.hardware import spectrum
from cinder.hardware.spectrum import SpectrumRow


def entry(channel: str, dbm: int, ssid: str = "") -> SimpleNamespace:
    return SimpleNamespace(channel=channel, dbm=dbm, ssid=ssid,
                           vendor="", signal=0)


def test_wifi_row_aggregates_channels():
    row = spectrum.wifi_row([
        entry("6", -42, "FIELD-LAB"),
        entry("6", -70, "lab-guest"),
        entry("11", -55, "cinder-demo"),
        entry("1", -88, "open"),
    ], "2.4")
    assert row.meta["kind"] == "wifi"
    assert row.meta["aps"] == 4
    assert row.values[5] == -42          # channel 6
    assert row.values[10] == -55         # channel 11
    assert row.meta["counts"][5] == 2
    assert row.peak_index == 5
    assert row.peak_dbm == -42
    assert len(row.bins) == 14
    assert row.meta["quiet_channel"] in spectrum.WIFI_BANDS["2.4"]


def test_empty_wifi_row_is_noise_floor():
    row = spectrum.wifi_row([], "2.4")
    assert row.meta["aps"] == 0
    assert max(row.values) == spectrum.NOISE_FLOOR
    assert all(value == 0.0 for value in row.bins)


def test_parse_rtl_power_line():
    line = ("2026-12-04, 12:00:00, 88000000, 89000000, 200000, 50, "
            "-50.1, -80.2, -, -62.5")
    row = spectrum.parse_rtl_power_line(line, "FM")
    assert row is not None
    assert row.meta["kind"] == "sdr"
    assert row.meta["low_hz"] == 88_000_000
    assert row.meta["high_hz"] == 89_000_000
    assert row.values == (-50.1, -80.2, -62.5)
    assert row.peak_index == 0
    assert row.band == "FM"
    assert row.ticks[0][1] == "88.00"
    assert row.ticks[-1][1] == "89.00"


def test_parse_rtl_power_rejects_short_or_empty_lines():
    assert spectrum.parse_rtl_power_line("not a sweep") is None
    assert spectrum.parse_rtl_power_line(
        "2026-12-04, 12:00:00, 88000000, 89000000, 200000, 50") is None
    assert spectrum.parse_rtl_power_line(
        "2026-12-04, 12:00:00, 88000000, 89000000, 200000, 50, -, -") is None


def test_sim_session_history_source_and_band():
    session = spectrum.SpectrumSession(sim=True)
    assert len(session.rows) == 36
    assert session.sources() == ["wifi", "sdr"]
    assert session.bands() == list(spectrum.WIFI_BANDS)
    assert session.running() is False

    session.set_source("sdr")
    assert session.source == "sdr"
    assert session.band == "FM"
    assert session.bands() == list(spectrum.SDR_PRESETS)
    session.cycle_band()
    assert session.band in spectrum.SDR_PRESETS
    session.cycle_source()
    assert session.source == "wifi"


def test_preview_replaces_history_with_a_cached_row(monkeypatch):
    session = spectrum.SpectrumSession(sim=True)
    monkeypatch.setattr(spectrum.wifi, "cached_networks", lambda: [
        entry("6", -44, "FIELD-LAB"), entry("11", -61, "cinder-demo")])
    row = session.preview()
    assert row is not None
    assert row.meta["cached"] is True
    assert row.meta["aps"] == 2
    assert list(session.rows) == [row]


def test_sim_sample_and_export(tmp_path: Path):
    session = spectrum.SpectrumSession(SimpleNamespace(data=tmp_path), sim=True)
    session.start()
    row = session.sample()
    assert row is not None
    assert len(session.rows) == 37
    assert session.status()["rows"] == 37

    class Job:
        def __init__(self):
            self.lines = []
        def log(self, line):
            self.lines.append(line)
        def progress(self, *_args):
            pass

    job = Job()
    path = session.export(job)
    assert path.exists()
    assert "timestamp,source,band,index,dbm,normalised" in path.read_text()
    session.stop()


def test_waterfall_image_preserves_palette():
    from cinder.screens.spectrum import waterfall_image

    row = SpectrumRow(
        ts=0.0, band="WI-FI 2.4G",
        bins=(0.0, 0.5, 1.0), values=(-100.0, -60.0, -25.0),
        ticks=((0.0, "1"), (1.0, "3")), peak_index=2, peak_dbm=-25.0)
    image = waterfall_image([row], 30, 12)
    assert image.size == (30, 12)
    # The strongest bin must be warmer than the quiet one.
    left = image.getpixel((0, 11))
    right = image.getpixel((29, 11))
    assert right[0] > left[0]
    assert right[1] > left[1]
    assert right[2] > left[2]
