"""Radio adapter leases, picker helpers and cleanup."""

from __future__ import annotations


def test_monitor_lease_excludes_other_owners():
    from cinder.hardware import radio

    radio.release("a")
    radio.release("b")
    held = radio.acquire("a")
    assert held.ok
    blocked = radio.acquire("b")
    assert not blocked.ok
    assert blocked.holder == "a"
    radio.release("a")
    assert radio.acquire("b").ok
    radio.release("b")


def test_bt_lease_decorator_returns_empty_when_busy():
    from cinder.hardware import radio

    radio.release_bt("one")
    radio.release_bt("two")
    held = radio.acquire_bt("one")
    assert held.ok

    @radio.bt_leased("two")
    def scan(job=None):
        return ["row"]

    assert scan() == []
    radio.release_bt("one")
    assert scan() == ["row"]


def test_status_lines_without_hardware(monkeypatch):
    from cinder.hardware import radio

    monkeypatch.setattr(radio, "interface_rows", lambda: [{
        "name": "wlan9", "mac": "02:00:00:00:00:09", "type": "managed",
        "usb": True, "driver": "test", "default": False,
        "monitor": True, "ap": True,
    }])
    monkeypatch.setattr(radio, "default_iface", lambda: "wlan0")
    lines = radio.status_lines()
    assert "# radio adapters" in lines
    assert any("wlan9" in line for line in lines)
    assert any("monitor" in line for line in lines)
