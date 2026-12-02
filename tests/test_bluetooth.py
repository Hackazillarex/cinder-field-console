"""Bluetooth active recon parsing, defensive baseline and screen wiring."""

from __future__ import annotations

from types import SimpleNamespace

from cinder.hardware import bluetooth
from cinder.screens.bluetooth import BluetoothScreen, BluetoothScanScreen

SHOW = """Controller F0:40:AF:90:8B:6F (public)
\tManufacturer: 0x0131 (305)
\tName: cinder
\tAlias: cinder
\tClass: 0x00000000 (0)
\tPowered: yes
\tDiscoverable: no
\tPairable: no
\tDiscovering: no
"""

SCAN = """hci0 type 7 discovering on
Discovery started
hci0 dev_found: 28:B2:62:E8:47:73 type LE Random rssi -31 flags 0x0004 
AD flags 0x00 
eir_len 31
name PBL-8C4F00065060
hci0 dev_found: 7e:57:58:02:6a:a2 type LE Public rssi -77 flags 0x0000 
AD flags 0x06 
eir_len 29
hci0 dev_found: 28:B2:62:E8:47:73 type LE Random rssi -41 flags 0x0004 
AD flags 0x00 
eir_len 31
hci0 dev_found: AA:BB:CC:DD:EE:FF type BR/EDR Public rssi -60 flags 0x0000 
AD flags 0x00 
eir_len 0
"""


def test_parse_btmgmt_scan_dedupes_and_keeps_best_fields():
    rows = bluetooth.parse_btmgmt_scan(SCAN)
    assert len(rows) == 3
    by_addr = {d.address: d for d in rows}
    first = by_addr["28:B2:62:E8:47:73"]
    assert first.rssi == -41
    assert first.address_type == "LE Random" or first.address_type == "Random"
    assert first.name == "PBL-8C4F00065060"
    assert first.ad_flags == "0x00"
    assert by_addr["7E:57:58:02:6A:A2"].address_type == "LE Public"
    assert by_addr["AA:BB:CC:DD:EE:FF"].address_type == "BR/EDR Public"
    assert by_addr["AA:BB:CC:DD:EE:FF"].random_address is False


def test_adapter_fields_reads_controller_and_flags(monkeypatch):
    monkeypatch.setattr(bluetooth, "adapter_info", lambda: SHOW.splitlines())
    fields = bluetooth.adapter_fields()
    assert fields["controller"] == "F0:40:AF:90:8B:6F"
    assert fields["name"] == "cinder"
    assert fields["powered"] == "yes"
    assert fields["discoverable"] == "no"
    assert fields["discovering"] == "no"


def test_baseline_round_trip_and_new_addresses(tmp_path):
    paths = SimpleNamespace(data=tmp_path)
    known = [bluetooth.BTDevice("28:B2:62:E8:47:73", "keyboard"),
             bluetooth.BTDevice("7e:57:58:02:6a:a2", "phone")]
    target = bluetooth.save_baseline(paths, known)
    assert target == tmp_path / "bluetooth" / "baseline.json"

    baseline = bluetooth.load_baseline(paths)
    assert baseline == {
        "28:B2:62:E8:47:73": "keyboard",
        "7E:57:58:02:6A:A2": "phone",
    }
    assert bluetooth.new_addresses(known, baseline) == set()
    seen = known + [bluetooth.BTDevice("AA:BB:CC:DD:EE:FF", "new")]
    assert bluetooth.new_addresses(seen, baseline) == {"AA:BB:CC:DD:EE:FF"}


def test_missing_or_broken_baseline_is_empty(tmp_path):
    paths = SimpleNamespace(data=tmp_path)
    assert bluetooth.load_baseline(paths) == {}
    path = bluetooth.baseline_path(paths)
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    assert bluetooth.load_baseline(paths) == {}


def test_posture_lines_flags_open_adapter(monkeypatch, tmp_path):
    monkeypatch.setattr(bluetooth, "adapter_info", lambda: [
        "Controller F0:40:AF:90:8B:6F (public)",
        "\tName: cinder",
        "\tPowered: yes",
        "\tDiscoverable: yes",
        "\tPairable: no",
        "\tDiscovering: no",
    ])
    monkeypatch.setattr(bluetooth, "paired_devices", lambda: [
        bluetooth.BTDevice("28:B2:62:E8:47:73", "keyboard", paired=True),
    ])
    monkeypatch.setattr(bluetooth, "load_baseline", lambda paths: {"AA:BB:CC:DD:EE:FF": "x"})
    text = "\n".join(bluetooth.posture_lines(SimpleNamespace(data=tmp_path)))
    assert "F0:40:AF:90:8B:6F" in text
    assert "adapter is discoverable" in text
    assert "28:B2:62:E8:47:73  keyboard" in text
    assert "baseline     1 known" in text


def test_scan_uses_btmgmt_and_merges_known_names(monkeypatch):
    calls = []

    def fake_tool(name):
        return f"/usr/bin/{name}" if name in {"btmgmt", "bluetoothctl"} else None

    def fake_run(argv, timeout=8.0, input_text=None):
        calls.append(argv)
        if "btmgmt" in argv:
            return 0, SCAN, ""
        if argv[:2] == ["bluetoothctl", "devices"]:
            return 0, "Device 28:B2:62:E8:47:73 Keyboard\n", ""
        if argv[:3] == ["bluetoothctl", "devices", "Paired"]:
            return 0, "Device 28:B2:62:E8:47:73 Keyboard\n", ""
        return 1, "", ""

    monkeypatch.setattr(bluetooth, "tool", fake_tool)
    monkeypatch.setattr(bluetooth, "run", fake_run)

    rows = bluetooth.scan(2)
    assert ["btmgmt", "--timeout", "2", "find"] in calls
    assert all("-l" not in call for call in calls if "btmgmt" in call)
    by_addr = {d.address: d for d in rows}
    assert by_addr["28:B2:62:E8:47:73"].paired is True
    assert by_addr["28:B2:62:E8:47:73"].name == "Keyboard"
    assert by_addr["AA:BB:CC:DD:EE:FF"].paired is False
    # Strongest signal first.
    assert rows[0].address == "AA:BB:CC:DD:EE:FF" or rows[0].rssi >= rows[-1].rssi


def test_scan_retries_when_bluez_reports_busy(monkeypatch):
    attempts = {"n": 0}

    def fake_tool(name):
        return f"/usr/bin/{name}" if name in {"btmgmt", "bluetoothctl"} else None

    def fake_run(argv, timeout=8.0, input_text=None):
        if "btmgmt" in argv:
            attempts["n"] += 1
            if attempts["n"] == 1:
                return 1, "Unable to start discovery. status 0x0a (Busy)", ""
            return 0, SCAN, ""
        if argv[:3] == ["bluetoothctl", "devices", "Paired"]:
            return 0, "", ""
        if argv[:2] == ["bluetoothctl", "devices"]:
            return 0, "", ""
        return 1, "", ""

    monkeypatch.setattr(bluetooth, "tool", fake_tool)
    monkeypatch.setattr(bluetooth, "run", fake_run)
    monkeypatch.setattr(bluetooth.time, "sleep", lambda seconds: None)
    rows = bluetooth.scan(2)
    assert attempts["n"] == 2
    assert len(rows) == 3


def test_scan_falls_back_to_bluetoothctl(monkeypatch):
    def fake_tool(name):
        return f"/usr/bin/{name}" if name in {"btmgmt", "bluetoothctl"} else None

    def fake_run(argv, timeout=8.0, input_text=None):
        if "btmgmt" in argv:
            return 1, "", "timed out"
        if argv[:2] == ["bluetoothctl", "devices"]:
            return 0, "", ""
        if argv[:3] == ["bluetoothctl", "devices", "Paired"]:
            return 0, "", ""
        if "scan" in argv and "on" in argv:
            return 0, ("[NEW] Device 28:B2:62:E8:47:73 Keyboard\n"
                       "[NEW] Device AA:BB:CC:DD:EE:FF Beacon\n"), ""
        return 1, "", ""

    monkeypatch.setattr(bluetooth, "tool", fake_tool)
    monkeypatch.setattr(bluetooth, "run", fake_run)
    rows = bluetooth.scan(2)
    assert {d.address for d in rows} == {"28:B2:62:E8:47:73", "AA:BB:CC:DD:EE:FF"}


def test_bluetooth_screen_lists_defensive_actions(tmp_path):
    from cinder.app import App

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = BluetoothScreen(app)
        app.push(screen)
        labels = [item.label for item in screen.all_items]
        assert "Adapter info" in labels
        assert "Defensive posture" in labels
        assert "Paired devices" in labels
        assert "Active recon" in labels
        assert "Scan & compare" in labels
        assert "Save baseline" in labels
    finally:
        app.shutdown()


def test_recon_screen_marks_new_devices(tmp_path):
    from cinder.app import App

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        rows = [bluetooth.BTDevice("28:B2:62:E8:47:73", "Keyboard", rssi=-40),
                bluetooth.BTDevice("AA:BB:CC:DD:EE:FF", "Beacon", rssi=-70)]
        screen = BluetoothScanScreen(app, rows, {"AA:BB:CC:DD:EE:FF"})
        app.push(screen)
        assert screen.subtitle == "2 seen, 1 new"
        labels = [item.label for item in screen.all_items]
        assert "Keyboard" in labels
        assert "NEW  Beacon" in labels
        assert screen.all_items[0].detail == "28:B2:62:E8:47:73  -40dBm"
    finally:
        app.shutdown()
