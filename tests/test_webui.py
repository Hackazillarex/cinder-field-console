"""Virtual Cardputer web UI: key mapping, frame mirror, HTTP and settings."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest
from PIL import Image

from cinder.webui import FrameMirror, VirtualWebUI, parse_key


def test_parse_key_letters_and_modifiers():
    event = parse_key("a")
    assert event.key == "a" and event.ch == "a"
    assert not event.shift and not event.ctrl and not event.alt

    event = parse_key("A", ["shift"])
    assert event.key == "a" and event.ch == "A" and event.shift

    event = parse_key("q", ["ctrl"])
    assert event.key == "q" and event.ctrl

    event = parse_key("x", ["ctrl", "alt"])
    assert event.ctrl and event.alt


def test_parse_key_symbols_named_and_errors():
    event = parse_key("!")
    assert event.key == "1" and event.ch == "!" and event.shift
    event = parse_key("_")
    assert event.key == "minus" and event.ch == "_" and event.shift
    assert parse_key("-").key == "minus"
    assert parse_key(" ").key == "space"
    assert parse_key("ok").key == "enter"
    assert parse_key("back").key == "esc"
    assert parse_key("up").key == "up"
    assert parse_key("f12").key == "f12"
    assert parse_key("pgdn").key == "pagedown"

    with pytest.raises(ValueError):
        parse_key("")
    with pytest.raises(ValueError):
        parse_key("not-a-key")
    with pytest.raises(ValueError):
        parse_key("a", ["meta"])
    with pytest.raises(ValueError):
        parse_key(None)


def test_frame_mirror_encodes_and_caches():
    mirror = FrameMirror()
    blank, version = mirror.png()
    assert blank.startswith(b"\x89PNG")
    assert version == 0
    assert mirror.png() == (blank, 0)

    mirror.update(Image.new("RGB", (320, 170), (10, 20, 30)))
    first, version = mirror.png()
    assert version == 1
    assert first.startswith(b"\x89PNG")
    assert mirror.png() == (first, 1)

    mirror.update(Image.new("RGB", (320, 170), (40, 50, 60)))
    second, version = mirror.png()
    assert version == 2
    assert second != first


def _post(base: str, path: str, payload: dict, token: str = "tok"):
    request = urllib.request.Request(
        base + path + "?token=" + token,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    return urllib.request.urlopen(request, timeout=5)


def test_webui_http_token_frame_and_keys(tmp_path):
    from cinder.app import App

    app = App(sim=True, data_dir=tmp_path / "data")
    ui = None
    try:
        app.push_initial()
        app.draw()
        ui = VirtualWebUI(app.paths, app, port=0, host="127.0.0.1", token="tok")
        ui.start()
        assert ui.running and ui.port > 0
        app.draw()
        base = f"http://127.0.0.1:{ui.port}"

        with urllib.request.urlopen(base + "/api/status?token=tok", timeout=5) as reply:
            status = json.loads(reply.read())
        assert status["ok"]
        assert status["width"] == 320 and status["height"] == 170
        assert status["screen"] >= 1
        assert status["screen_title"]

        with urllib.request.urlopen(base + "/frame.png?token=tok", timeout=5) as reply:
            frame = reply.read()
        assert frame.startswith(b"\x89PNG")

        with urllib.request.urlopen(base + "/?token=tok", timeout=5) as reply:
            page = reply.read().decode("utf-8")
        assert "VIRTUAL CARDPUTER" in page
        assert "__TOKEN_JSON__" not in page
        assert '"tok"' in page

        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(base + "/api/status?token=nope", timeout=5)
        assert excinfo.value.code == 401
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(base + "/frame.png", timeout=5)
        assert excinfo.value.code == 401

        with _post(base, "/api/key", {"key": "down", "mods": []}) as reply:
            assert json.loads(reply.read())["ok"]
        with _post(base, "/api/key", {"key": "A", "mods": ["shift"]}) as reply:
            assert json.loads(reply.read())["ok"]
        events = app.input.poll(0)
        assert [event.key for event in events] == ["down", "a"]
        assert events[1].ch == "A" and events[1].shift

        with pytest.raises(urllib.error.HTTPError) as excinfo:
            _post(base, "/api/key", {"key": "q", "mods": ["ctrl"]})
        assert excinfo.value.code == 400
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            _post(base, "/api/key", {"key": "bogus"})
        assert excinfo.value.code == 400
        assert app.input.poll(0) == []
    finally:
        if ui is not None:
            ui.stop()
        app.shutdown()


def test_app_webui_lifecycle_and_settings_entry(tmp_path):
    from cinder.app import App
    from cinder.screens.settings import SettingsScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.push_initial()
        ui = app.start_webui(port=0, host="127.0.0.1")
        assert app.webui is ui and ui.running
        assert ui.primary_url.startswith("http://")
        assert ui.mirror.version >= 0

        screen = SettingsScreen(app)
        app.push(screen)
        screen.refresh()
        labels = [item.label for item in screen.all_items]
        assert "Virtual web UI" in labels
        assert "Web UI address" in labels
        assert "Web UI port" in labels
        assert "Web UI autostart" in labels
        app.draw()

        app.stop_webui()
        assert app.webui is None and not ui.running
    finally:
        app.shutdown()


def test_webui_panic_and_unknown_route(tmp_path):
    from cinder.app import App

    app = App(sim=True, data_dir=tmp_path / "data")
    ui = None
    try:
        app.push_initial()
        ui = VirtualWebUI(app.paths, app, port=0, host="127.0.0.1", token="tok")
        ui.start()
        base = f"http://127.0.0.1:{ui.port}"
        with _post(base, "/api/panic", {}) as reply:
            assert json.loads(reply.read())["action"] == "panic"
        events = app.input.poll(0)
        assert len(events) == 1
        assert events[0].key == "x" and events[0].ctrl
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(base + "/nope?token=tok", timeout=5)
        assert excinfo.value.code == 404
    finally:
        if ui is not None:
            ui.stop()
        app.shutdown()


def test_local_address_filters_loopback_and_link_local():
    from cinder.webui import _add_address

    found = []
    _add_address(found, "127.0.0.1")
    _add_address(found, "169.254.10.20")
    _add_address(found, "10.0.0.5")
    _add_address(found, "10.0.0.5")
    _add_address(found, "not-an-address")
    assert found == ["10.0.0.5"]


def test_tokenless_page_still_shows_the_cardputer(tmp_path):
    from cinder.app import App

    app = App(sim=True, data_dir=tmp_path / "data")
    ui = None
    try:
        app.push_initial()
        ui = VirtualWebUI(app.paths, app, port=0, host="127.0.0.1", token="tok")
        ui.start()
        base = f"http://127.0.0.1:{ui.port}"
        with urllib.request.urlopen(base + "/", timeout=5) as reply:
            page = reply.read().decode("utf-8")
            assert reply.status == 200
        assert "VIRTUAL CARDPUTER" in page
        assert 'let TOKEN = "";' in page
        assert "Cinder access token" in page
    finally:
        if ui is not None:
            ui.stop()
        app.shutdown()


def test_webui_falls_back_when_the_requested_port_is_busy(tmp_path):
    import socket

    from cinder.app import App

    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    blocked = blocker.getsockname()[1]
    app = App(sim=True, data_dir=tmp_path / "data")
    ui = None
    try:
        app.push_initial()
        ui = VirtualWebUI(app.paths, app, port=blocked, host="127.0.0.1",
                          token="tok")
        ui.start()
        assert ui.port != blocked
        assert ui.fallback_from == blocked
        status = ui.status()
        assert status["fallback_from"] == blocked
        assert status["mirror_attached"] is True
        assert status["addresses"] == ["127.0.0.1"]
        assert status["lan_ready"] is False
    finally:
        if ui is not None:
            ui.stop()
        blocker.close()
        app.shutdown()
