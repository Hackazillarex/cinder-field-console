"""KTOX discovery, services, loot and screen tests."""

from __future__ import annotations

from pathlib import Path

from cinder.hardware import ktox
from cinder.hardware.ktox import Install


class Job:
    def __init__(self):
        self.lines = []

    def log(self, line):
        self.lines.append(str(line))

    def progress(self, *_args, **_kwargs):
        pass


def test_discover_and_version(tmp_path):
    (tmp_path / "ktox.py").write_text('VERSION = "1.0"\n', encoding="utf-8")
    (tmp_path / "web_server.py").write_text("", encoding="utf-8")
    install = ktox.discover(root=tmp_path)
    assert install is not None
    assert install.root == tmp_path.resolve()
    assert install.version == "1.0"
    assert install.web_server is not None
    assert ktox.discover(root=tmp_path / "missing") is None


def test_loot_files_and_safe_preview(tmp_path):
    install = Install(root=tmp_path)
    root = tmp_path / "loot" / "nested"
    root.mkdir(parents=True)
    (root / "creds.txt").write_text("user=lab\n", encoding="utf-8")
    (root / "capture.pcap").write_bytes(b"\x00\x01")
    rows = ktox.loot_files(install)
    names = {row["name"] for row in rows}
    assert {"creds.txt", "capture.pcap"} <= names
    assert "user=lab" in ktox.read_loot(install, root / "creds.txt")
    assert ktox.read_loot(install, root / "capture.pcap") == ""
    outside = tmp_path / "ktox.py"
    outside.write_text("secret", encoding="utf-8")
    assert ktox.read_loot(install, outside) == ""


def test_status_lines_and_capability(tmp_path, monkeypatch):
    install = Install(root=tmp_path, version="1.0")
    monkeypatch.setattr(ktox, "service_states",
                        lambda: {name: "active" for name in ktox.SERVICE_NAMES})
    monkeypatch.setattr(ktox, "webui_running", lambda port=None: True)
    monkeypatch.setattr(ktox, "primary_url", lambda: "http://10.0.0.5:8080/")
    monkeypatch.setattr(ktox, "webui_token", lambda value: "tok")
    monkeypatch.setattr(ktox, "tool_status",
                        lambda: {"nmap": True, "scapy": False})
    lines = ktox.status_lines(install)
    text = "\n".join(lines)
    assert str(tmp_path) in text
    assert "http://10.0.0.5:8080/" in text
    assert "not installed" in "\n".join(ktox.status_lines(None))

    monkeypatch.setattr(ktox, "discover", lambda root=None: install)
    monkeypatch.setattr(ktox, "tool_status", lambda: {"nmap": True})
    cap = ktox.capability()
    assert cap.status == "ready"
    monkeypatch.setattr(ktox, "tool_status", lambda: {"nmap": False})
    assert ktox.capability().status == "degraded"


def test_start_refuses_when_cinder_radio_is_busy(tmp_path, monkeypatch):
    monkeypatch.setattr(ktox.radio, "busy", lambda: "recon")
    job = Job()
    assert not ktox.start_services(Install(root=tmp_path), job)
    assert any("busy" in line for line in job.lines)


def test_start_and_stop_services(tmp_path, monkeypatch):
    monkeypatch.setattr(ktox.radio, "busy", lambda: "")
    monkeypatch.setattr(ktox, "unit_exists",
                        lambda name: name in ("ktox-device", "ktox-webui"))
    monkeypatch.setattr(ktox, "run", lambda argv, timeout=8: (0, "", ""))
    monkeypatch.setattr(ktox, "webui_running", lambda port=None: True)
    monkeypatch.setattr(ktox, "primary_url", lambda: "http://10.0.0.5:8080/")
    monkeypatch.setattr(ktox, "webui_token", lambda value: "tok")
    job = Job()
    assert ktox.start_services(Install(root=tmp_path), job)
    assert any("KTOX WebUI" in line for line in job.lines)
    assert any("token tok" in line for line in job.lines)

    job = Job()
    assert ktox.stop_services(job)
    assert any("stopped" in line for line in job.lines)


def test_screens_construct(tmp_path, monkeypatch):
    from cinder.app import App
    from cinder.screens.ktox import KtoxLootScreen, KtoxScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        monkeypatch.setattr(ktox, "discover", lambda root=None: None)
        screen = KtoxScreen(app)
        app.push(screen)
        app.draw()
        labels = [item.label for item in screen.all_items]
        assert "KTOX not installed" in labels
        assert "Install KTOX" in labels

        install = Install(root=tmp_path, version="1.0")
        (tmp_path / "loot").mkdir()
        (tmp_path / "loot" / "creds.txt").write_text("x", encoding="utf-8")
        monkeypatch.setattr(ktox, "discover", lambda root=None: install)
        monkeypatch.setattr(ktox, "service_states",
                            lambda: {name: "inactive"
                                     for name in ktox.SERVICE_NAMES})
        monkeypatch.setattr(ktox, "webui_running", lambda port=None: False)
        monkeypatch.setattr(ktox, "primary_url",
                            lambda: "http://10.0.0.5:8080/")
        screen = KtoxScreen(app)
        app.push(screen)
        app.draw()
        labels = [item.label for item in screen.all_items]
        assert "KTOX WebUI" in labels
        assert "Loot" in labels
        assert "Safety / radio" in labels
        assert "Install Apps shortcut" in labels

        loot = KtoxLootScreen(app, install)
        app.push(loot)
        app.draw()
        assert loot.rows and loot.rows[0]["name"] == "creds.txt"
    finally:
        app.shutdown()


def test_install_clones_copies_and_installs_units(tmp_path, monkeypatch):
    source = tmp_path / "KTOX_Pi"
    target = tmp_path / "KTOx"
    units = tmp_path / "systemd"
    source.mkdir()
    (source / "ktox.py").write_text('VERSION = "1.0"\n', encoding="utf-8")
    (source / "device_server.py").write_text("", encoding="utf-8")
    (source / "web_server.py").write_text("", encoding="utf-8")
    (source / "requirements.txt").write_text("rich\n", encoding="utf-8")

    calls = []

    def fake_stream(job, argv, timeout=30, env=None, cwd=None):
        calls.append(list(argv))
        return 0

    def fake_discover(root=None):
        check = Path(root) if root is not None else target
        return Install(root=check, version="1.0") \
            if (check / "ktox.py").is_file() else None

    monkeypatch.setattr(ktox, "KTOX_SOURCE", source)
    monkeypatch.setattr(ktox, "KTOX_TARGET", target)
    monkeypatch.setattr(ktox, "UNIT_DIR", units)
    monkeypatch.setattr(ktox, "stream_command", fake_stream)
    monkeypatch.setattr(ktox, "discover", fake_discover)
    monkeypatch.setattr(ktox, "install_app_shortcut", lambda: (True, "added"))
    monkeypatch.setattr(ktox, "tool", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(ktox, "run", lambda argv, timeout=8: (0, "", ""))
    monkeypatch.setattr(ktox.radio, "busy", lambda: "")
    monkeypatch.setattr(ktox.os, "geteuid", lambda: 0)

    job = Job()
    assert ktox.install(job)
    assert (target / "ktox.py").is_file()
    assert (target / ".webui_token").is_file()
    assert (units / "ktox-device.service").is_file()
    assert (units / "ktox-webui.service").is_file()
    assert any("KTOX 1.0" in line for line in job.lines)
    assert any("added" in line for line in job.lines)
    assert any("apt-get" in " ".join(argv) for argv in calls)
