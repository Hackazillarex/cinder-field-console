"""ZeroDesk service helper tests."""

from __future__ import annotations

from cinder.hardware import zerodesk


def test_address_is_http_and_uses_port(monkeypatch):
    monkeypatch.setattr(zerodesk, "local_ip", lambda: "192.168.1.50")
    assert zerodesk.address() == "http://192.168.1.50:8686"


def test_status_lines_without_install(monkeypatch):
    monkeypatch.setattr(zerodesk, "installed", lambda: False)
    text = "\n".join(zerodesk.status_lines())
    assert "installed  no" in text
    assert "Install / update" in text


def test_control_rejects_unknown_action(monkeypatch):
    monkeypatch.setattr(zerodesk, "installed", lambda: True)
    ok, message = zerodesk.control("explode")
    assert not ok
    assert "unsupported" in message
