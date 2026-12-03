"""BLE tracker advertisement parsing, history and screen tests."""

from __future__ import annotations

from cinder.hardware import tracker


SAMPLE = """
> HCI Event: LE Meta Event (0x3e) plen 43
      LE Advertising Report (0x02)
        Num reports: 1
        Event type: Non connectable undirected - ADV_NONCONN_IND (0x03)
        Address type: Random (0x01)
        Address: 11:22:33:44:55:66 (Non-Resolvable)
        Data length: 18
        Advertising Data[18]:
        02 01 06 0a ff 4c 00 12 19 aa bb cc dd ee ff
        Company: Apple, Inc. (76)
          Type: Unknown (18)
        RSSI: -55 dBm (0xc9)
> HCI Event: LE Meta Event (0x3e) plen 20
      LE Advertising Report (0x02)
        Address type: Public (0x00)
        Address: AA:BB:CC:DD:EE:FF (OUI AA-BB-CC)
        Data length: 14
        Advertising Data[14]:
        02 01 06 09 09 54 69 6c 65 20 54 61 67
        RSSI: -70 dBm (0xba)
> HCI Event: LE Meta Event (0x3e) plen 20
      LE Advertising Report (0x02)
        Address type: Random (0x01)
        Address: 22:33:44:55:66:77 (Non-Resolvable)
        Data length: 12
        Advertising Data[12]:
        02 01 06 03 03 5a fd 05 ff 75 00 01
        Company: Samsung Electronics Co. Ltd. (117)
        RSSI: -80 dBm (0xb0)
> HCI Event: LE Meta Event (0x3e) plen 20
      LE Advertising Report (0x02)
        Address type: Public (0x00)
        Address: 02:00:00:00:00:01 (OUI 02-00-00)
        Data length: 10
        Advertising Data[10]:
        02 01 06 05 ff c4 00 01 02
        Company: LG Electronics (196)
        RSSI: -60 dBm (0xc4)
"""


def test_parse_tracker_patterns():
    rows = tracker.parse_records(SAMPLE)
    by_address = {row.address: row for row in rows}
    assert by_address["11:22:33:44:55:66"].kind == "findmy"
    assert by_address["AA:BB:CC:DD:EE:FF"].kind == "tile"
    assert by_address["AA:BB:CC:DD:EE:FF"].name == "Tile Tag"
    assert by_address["22:33:44:55:66:77"].kind == "smarttag"
    assert by_address["02:00:00:00:00:01"].kind == "ble"
    assert len([row for row in rows if row.is_tracker]) == 3


def test_monitor_history_and_following(monkeypatch):
    row = tracker.TrackerDevice("11:22:33:44:55:66", "Tag", "findmy",
                                "Apple, Inc.", 76, "Random", -50)
    monkeypatch.setattr(tracker, "scan", lambda seconds, job=None: [row])
    times = iter([0.0, 30.0, 70.0])
    monkeypatch.setattr(tracker.time, "time", lambda: next(times))
    monitor = tracker.TrackerMonitor()
    monitor.scan_once()
    monitor.scan_once()
    monitor.scan_once()
    saved = monitor.devices["11:22:33:44:55:66"]
    assert saved.hits == 3
    assert saved.following
    assert monitor.status()["trackers"] == 1
    assert monitor.status()["following"] == 1
    assert monitor.take_alerts()


def test_tracker_screens_construct(tmp_path):
    from cinder.app import App
    from cinder.screens.tracker import TrackerListScreen, TrackerScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = TrackerScreen(app)
        app.push(screen)
        app.draw()
        assert any(item.label == "Start monitor" for item in screen.all_items)
        monitor = __import__("cinder.hardware.tracker", fromlist=["tracker"]).TrackerMonitor()
        monitor.devices["AA:BB:CC:DD:EE:FF"] = tracker.TrackerDevice(
            "AA:BB:CC:DD:EE:FF", "Tile", "tile", "Tile", None, "Public", -60,
            hits=1)
        listing = TrackerListScreen(app, monitor)
        app.push(listing)
        app.draw()
        app.pop()
    finally:
        app.shutdown()


def test_history_known_state_and_following(tmp_path, monkeypatch):
    from types import SimpleNamespace

    row = tracker.TrackerDevice("11:22:33:44:55:66", "Tag", "findmy",
                                "Apple, Inc.", 76, "Random", -50)
    monkeypatch.setattr(tracker, "scan", lambda seconds, job=None: [row])
    paths = SimpleNamespace(data=tmp_path)
    monitor = tracker.TrackerMonitor(paths=paths)
    monitor.scan_once()
    assert (tmp_path / "trackers" / "state.json").exists()
    assert (tmp_path / "trackers" / "sightings.jsonl").exists()
    saved = monitor.devices["11:22:33:44:55:66"]
    saved.first_seen = 0
    saved.last_seen = 70
    saved.hits = 3
    assert saved.following
    monitor.mark_known(saved.address)
    assert not saved.following
    restored = tracker.TrackerMonitor(paths=paths)
    assert restored.devices[saved.address].known
    assert saved.address in restored.known
