"""Evil Portal helpers, HTTP handler and screen tests."""

from __future__ import annotations

import csv
import http.client
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from cinder.hardware import evilportal


def make_paths(tmp_path: Path):
    app = tmp_path / "app"
    data = tmp_path / "data"
    templates = app / "assets" / "portals" / "en"
    templates.mkdir(parents=True)
    (templates / "test.html").write_text(
        '<!-- AP="Lab Portal" -->\n'
        "<!doctype html><html><body><h1>Sign in</h1>"
        "<form action='/post' method='post'>"
        "<input name='email' type='text'>"
        "<input name='password' type='password'>"
        "</form></body></html>\n",
        encoding="utf-8",
    )
    data.mkdir()
    return SimpleNamespace(app=app, data=data)


class Job:
    def __init__(self):
        self.lines = []
        self.cancel_event = threading.Event()

    def log(self, line):
        self.lines.append(str(line))

    def progress(self, *_args, **_kwargs):
        pass


def test_ap_tag_and_password_modes():
    assert evilportal.parse_ap_tag('<!-- AP="Free Wifi" -->') == "Free Wifi"
    assert evilportal.parse_ap_tag("<!-- AP=\"A B\" -->\n<html>") == "A B"
    assert evilportal.parse_ap_tag("<html>") == ""
    assert evilportal.clean_ssid("  a \n b  ") == "a b"
    assert evilportal.mask_password("hunter2", "full") == "hunter2"
    assert evilportal.mask_password("hunter2", "mask") == "h*****2"
    assert evilportal.mask_password("hunter2", "hidden") == "*hidden*"
    assert evilportal.mask_password("hunter2", "length") == "7 chars"


def test_templates_and_options(tmp_path):
    paths = make_paths(tmp_path)
    templates = evilportal.discover_templates(paths)
    assert len(templates) == 1
    assert templates[0].ap_name == "Lab Portal"

    options = evilportal.PortalOptions(template=str(templates[0].path),
                                       ap_name="Lab Portal", channel=11,
                                       duration=30)
    evilportal.save_options(paths, options)
    loaded = evilportal.load_options(paths)
    assert loaded.template == str(templates[0].path)
    assert loaded.channel == 11
    assert loaded.duration == 30
    assert evilportal.validate_options(paths, loaded) == []

    custom = paths.data / "portals" / "custom.html"
    custom.parent.mkdir(parents=True)
    custom.write_text("<html>custom</html>", encoding="utf-8")
    found = evilportal.template_from_path(paths, "custom.html")
    assert found is not None and found.path == custom.resolve()

    bruce = paths.app / "assets" / "portals" / "bruce" / "en"
    bruce.mkdir(parents=True)
    (bruce / "google.html").write_text("<html>bruce</html>", encoding="utf-8")
    bruce_rows = [row for row in evilportal.discover_templates(paths)
                  if row.source == "bruce"]
    assert len(bruce_rows) == 1
    assert bruce_rows[0].name == "Bruce Google"
    assert bruce_rows[0].csv_stem == "bruce_google"
    assert "AGPL" in bruce_rows[0].detail

    broken = evilportal.PortalOptions(template=str(templates[0].path),
                                      ap_name="X", channel=99,
                                      gateway="not-an-ip", duration=2,
                                      deauth=True, target_bssid="nope")
    errors = evilportal.validate_options(paths, broken)
    assert any("channel" in error for error in errors)
    assert any("gateway" in error for error in errors)
    assert any("duration" in error for error in errors)
    assert any("BSSID" in error for error in errors)


def test_credential_store_and_lines(tmp_path):
    paths = make_paths(tmp_path)
    target = evilportal.loot_root(paths) / "test_creds.csv"
    store = evilportal.CredentialStore(target, "Lab Portal", "full")
    store.capture([("email", "a@b.test"), ("password", "hunter2")])
    store.capture([("password", "second")], valid=False)
    assert store.total() == 2

    with target.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == ["timestamp", "ssid", "fields", "valid"]
    assert "password: hunter2" in rows[1][2]
    assert rows[2][3] == "false"

    lines = evilportal.credential_lines(paths)
    assert any("password: hunter2" in line for line in lines)
    assert evilportal.credential_count(paths) == 2


def test_portal_http_server_capture_and_admin(tmp_path):
    paths = make_paths(tmp_path)
    template = evilportal.discover_templates(paths)[0]
    text, tag, error = evilportal.read_template(template.path)
    assert not error and tag == "Lab Portal"

    store = evilportal.CredentialStore(
        evilportal.loot_root(paths) / "test_creds.csv", "Lab Portal", "full")
    options = evilportal.PortalOptions(template=str(template.path),
                                       ap_name="Lab Portal",
                                       gateway="127.0.0.1")
    journal = []
    server = evilportal.PortalHTTPServer(
        ("127.0.0.1", 0), text, store, options, "secret-token",
        journal.append, job=Job(),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % server.server_address[1]
    try:
        with urllib.request.urlopen(base + "/", timeout=5) as response:
            body = response.read().decode()
            assert response.status == 200
            assert "<form" in body

        payload = urllib.parse.urlencode(
            {"email": "user@example.test", "password": "hunter2"}).encode()
        request = urllib.request.Request(
            base + "/post", data=payload, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 200
            assert "Lab Portal" in response.read().decode()

        with urllib.request.urlopen(base + "/creds?token=secret-token", timeout=5) as response:
            page = response.read().decode()
            assert "hunter2" in page and "user@example.test" in page

        with urllib.request.urlopen(base + "/creds.csv?token=secret-token",
                                    timeout=5) as response:
            csv_text = response.read().decode()
            assert csv_text.startswith("timestamp,ssid,fields,valid")
            assert "hunter2" in csv_text

        ssid_payload = urllib.parse.urlencode({"ssid": "Lab Two"}).encode()
        ssid_request = urllib.request.Request(
            base + "/ssid?token=secret-token", data=ssid_payload, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(ssid_request, timeout=5) as response:
            assert response.status == 200
        assert server.pending_ssid == "Lab Two"

        with urllib.request.urlopen(base + "/clear?token=secret-token", timeout=5) as response:
            assert response.status == 200
        assert store.total() == 0

        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(base + "/creds?token=wrong", timeout=5)
        assert excinfo.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(base + "/ssid?token=wrong", timeout=5)
        assert excinfo.value.code == 404

        connection = http.client.HTTPConnection(
            "127.0.0.1", server.server_address[1], timeout=5)
        connection.request("GET", "/generate_204",
                           headers={"Host": "connectivitycheck.gstatic.com"})
        response = connection.getresponse()
        assert response.status == 302
        assert response.getheader("Location") == "http://127.0.0.1/"
        connection.close()
    finally:
        server.shutdown()
        server.server_close()


def test_evil_portal_screen_constructs(tmp_path):
    from cinder.app import App
    from cinder.screens.evilportal import EvilPortalScreen

    data = tmp_path / "data"
    (data / "portals").mkdir(parents=True)
    (data / "portals" / "lab.html").write_text(
        "<html><body><form action='/post'><input name='password'></form></body></html>",
        encoding="utf-8")
    app = App(sim=True, data_dir=data)
    try:
        screen = EvilPortalScreen(app)
        app.push(screen)
        app.draw()
        labels = [item.label for item in screen.all_items]
        assert "Start portal" in labels
        assert "Template" in labels
        assert "Captured credentials" in labels
        assert any(item.label == "Start portal" and item.enabled
                   for item in screen.all_items)
    finally:
        app.shutdown()


def test_portal_nat_and_filters(tmp_path):
    paths = make_paths(tmp_path)
    template = evilportal.discover_templates(paths)[0]
    options = evilportal.PortalOptions(
        template=str(template.path), ap_name="Lab", nat=True,
        allow_macs=["aa:bb:cc:dd:ee:01"], max_clients=5, isolate=True,
    )
    evilportal.save_options(paths, options)
    loaded = evilportal.load_options(paths)
    assert loaded.nat
    assert loaded.allow_macs == ["aa:bb:cc:dd:ee:01"]
    assert loaded.max_clients == 5
    assert loaded.isolate

    hostapd = tmp_path / "hostapd.conf"
    evilportal._write_hostapd(hostapd, "wlan0", "Lab", 6, loaded, tmp_path)
    text = hostapd.read_text()
    assert "macaddr_acl=1" in text
    assert "max_num_sta=5" in text
    assert "ap_isolate=1" in text
    assert (tmp_path / "allow_macs.txt").is_file()

    dns = tmp_path / "dnsmasq.conf"
    evilportal._write_dnsmasq(dns, "wlan0", "10.0.0.1", True)
    assert "no-resolv" not in dns.read_text()
    evilportal._write_dnsmasq(dns, "wlan0", "10.0.0.1", False)
    assert "no-resolv" in dns.read_text()
