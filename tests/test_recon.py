"""Passive recon parser, scanner snapshots and UI wiring."""

from __future__ import annotations

import json
import struct

from cinder.hardware import recon, wifi


def mac(value: str) -> bytes:
    return bytes.fromhex(value.replace(":", ""))


def radiotap(freq: int = 2437, dbm: int = -40) -> bytes:
    present = (1 << 3) | (1 << 5)
    return (b"\x00\x00" + struct.pack("<H", 13) + struct.pack("<I", present)
            + struct.pack("<HH", freq, 0) + struct.pack("<b", dbm))


def frame(fc: int, a1: str, a2: str, a3: str, body: bytes = b"") -> bytes:
    return (struct.pack("<H", fc) + b"\x00\x00" + mac(a1) + mac(a2) + mac(a3)
            + b"\x00\x00" + body)


def ie(tag: int, value: bytes) -> bytes:
    return bytes((tag, len(value))) + value


def beacon(ssid: str = "FIELD-LAB", bssid: str = "02:11:22:33:44:55",
           channel: int = 6, privacy: bool = True) -> bytes:
    fixed = b"\x00" * 8 + struct.pack("<HH", 100, 0x0011 if privacy else 0x0001)
    rsn = b"\x01\x00\x00\x0f\xac\x04\x01\x00\x00\x0f\xac\x04\x01\x00\x00\x0f\xac\x02\x00\x00"
    body = fixed + ie(0, ssid.encode()) + ie(3, bytes((channel,))) + ie(48, rsn)
    return radiotap() + frame(0x0080, bssid, bssid, bssid, body)


def probe(client: str = "aa:bb:cc:dd:ee:01", ssid: str = "HomeNet") -> bytes:
    body = ie(0, ssid.encode()) + ie(3, b"\x06")
    return radiotap() + frame(0x0040, "ff:ff:ff:ff:ff:ff", client,
                              "ff:ff:ff:ff:ff:ff", body)


def data(bssid: str = "02:11:22:33:44:55", client: str = "aa:bb:cc:dd:ee:01") -> bytes:
    return radiotap() + frame(0x0108, bssid, client, "02:00:00:00:00:99")


def test_parse_radiotap_and_beacon():
    rt_len, freq, dbm = recon.parse_radiotap(beacon())
    assert rt_len == 13
    assert freq == 2437
    assert dbm == -40
    event = recon.parse_frame(beacon())
    assert event is not None
    assert event["kind"] == "beacon"
    assert event["bssid"] == "02:11:22:33:44:55"
    assert event["ssid"] == "FIELD-LAB"
    assert event["channel"] == "6"
    assert event["security"] == "WPA2"


def test_parse_probe_and_data_events():
    req = recon.parse_frame(probe())
    assert req["kind"] == "probe_req"
    assert req["client"] == "aa:bb:cc:dd:ee:01"
    assert req["ssid"] == "HomeNet"
    row = recon.parse_frame(data())
    assert row["kind"] == "data"
    assert row["bssid"] == "02:11:22:33:44:55"
    assert row["client"] == "aa:bb:cc:dd:ee:01"


def test_scanner_builds_ap_client_and_probe_tables():
    scanner = recon.ReconScanner("wlan1mon")
    for payload in (beacon(), probe(), data()):
        event = recon.parse_frame(payload)
        assert event is not None
        scanner._ingest(event)
    snap = scanner.snapshot()
    assert snap["mode"] == "monitor"
    assert len(snap["aps"]) == 1
    ap = snap["aps"][0]
    assert ap.ssid == "FIELD-LAB"
    assert ap.clients == {"aa:bb:cc:dd:ee:01"}
    assert "aa:bb:cc:dd:ee:01" in {row.mac for row in snap["clients"]}
    assert snap["ssids"][0].ssid == "HomeNet"
    assert snap["ssids"][0].count == 1
    assert snap["packets"] == 3


def test_scanner_export(tmp_path):
    scanner = recon.ReconScanner("wlan1mon")
    scanner._ingest(recon.parse_frame(beacon()))
    target = scanner.export(tmp_path / "recon.json")
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["access_points"][0]["ssid"] == "FIELD-LAB"
    assert data["access_points"][0]["bssid"] == "02:11:22:33:44:55"
    assert isinstance(data["clients"], list)


def test_cached_snapshot():
    scanner = recon.ReconScanner("cache")
    scanner.load_cached([wifi.WifiNetwork("Cafe", "02:aa:bb:cc:dd:ee", 55,
                                          "11", "WPA2")])
    snap = scanner.snapshot()
    assert snap["mode"] == "cached"
    assert snap["aps"][0].ssid == "Cafe"
    assert snap["clients"] == []


def test_channels_for_bands():
    assert 1 in recon.channels_for({"2.4"})
    assert 36 in recon.channels_for({"5"})
    assert 52 not in recon.channels_for({"5"})
    assert 52 in recon.channels_for({"5dfs"})


def test_recon_screens_construct_and_draw(tmp_path):
    from cinder.app import App
    from cinder.screens.home import HomeScreen
    from cinder.screens.recon import (
        ReconAPDetailScreen,
        ReconAPScreen,
        ReconClientScreen,
        ReconGraphScreen,
        ReconSSIDScreen,
        ReconScreen,
    )

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.replace_root(HomeScreen(app))
        screen = ReconScreen(app)
        app.push(screen)
        app.draw()
        assert app.recon_scanner is not None
        from cinder.input.keys import KeyEvent
        assert screen.on_key(KeyEvent("right"))
        assert screen.metric_index == 1
        assert screen.on_key(KeyEvent("down"))
        assert screen.selected == 1
        for child in (ReconAPScreen(app), ReconClientScreen(app),
                      ReconSSIDScreen(app), ReconGraphScreen(app)):
            app.push(child)
            app.draw()
            app.pop()
        ap = app.recon_scanner.snapshot()["aps"][0]
        detail = ReconAPDetailScreen(app, ap)
        app.push(detail)
        app.draw()
        assert "Targeted Payload" in detail.actions
        assert "SCALPEL handshake" in detail.actions
    finally:
        app.shutdown()


def test_monitor_status_is_a_safe_report():
    ok, note = recon.monitor_status()
    assert isinstance(ok, bool)
    assert isinstance(note, str) and note
