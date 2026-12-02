"""BadUSB DuckyScript parsing, storage and payload-module integration."""

from __future__ import annotations

from cinder.app import App
from cinder.hardware import badusb
from cinder.jobs import Job
from cinder.screens.badusb import BadUSBScreen
from cinder.screens.home import HomeScreen
from cinder.screens.payloads import PayloadsScreen


def test_ducky_key_mapping_and_combo():
    assert badusb.ASCII_MAP["b"] == (0x00, 0x05)
    assert badusb.ASCII_MAP["."] == (0x00, 0x37)
    assert badusb.parse_combo(["CTRL", "ALT", "t"]) == (0x05, 0x17)
    assert badusb.parse_combo(["GUI", "r"]) == (0x08, 0x15)
    assert badusb.parse_combo(["ENTER"]) == (0, 0x28)
    assert badusb.parse_combo(["NOT-A-KEY"]) is None


def test_script_dirs_and_examples(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        user = badusb.script_dir(app.paths)
        assert user.is_dir()
        assert "badusb" in str(user)
        rows = badusb.script_files(app.paths)
        names = {path.name for path, builtin in rows if builtin}
        assert "01-windows-notepad.duck" in names
        assert "02-linux-terminal.duck" in names
        assert badusb.copy_examples(app.paths) == 3
        assert len(badusb.script_files(app.paths)) >= 3
    finally:
        app.shutdown()


def test_dry_run_parses_without_hid(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        script = tmp_path / "demo.duck"
        script.write_text(
            "REM test\n"
            "DEFAULT_DELAY 1\n"
            "DELAY 1\n"
            "STRING hello.\n"
            "CTRL ALT t\n"
            "REPEAT 2\n",
            encoding="utf-8",
        )
        job = Job("duck", lambda _job: None)
        assert badusb.run_script(script, app.paths, job, dry_run=True) == 0
        text = "\n".join(job.lines)
        assert "STRING 'hello.'" in text
        assert "KEY CTRL+ALT+t" in text
        assert "DuckyScript finished" in text
        assert "CircuitPython is not used" in text
    finally:
        app.shutdown()


def test_payloads_screen_exposes_badusb(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.replace_root(HomeScreen(app))
        screen = PayloadsScreen(app)
        app.push(screen)
        labels = [item.label for item in screen.all_items]
        assert labels[0] == "BadUSB / Ducky scripts"
        screen.on_activate(screen.all_items[0])
        assert isinstance(app.screen, BadUSBScreen)
        assert any(item.label == "HID gadget" for item in app.screen.all_items)
    finally:
        app.shutdown()
