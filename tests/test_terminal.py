"""Kali terminal input mapping and output buffering."""

from __future__ import annotations

from cinder.app import App
from cinder.input.keys import KeyEvent
from cinder.screens.terminal import TerminalScreen


def test_terminal_key_encoding(tmp_path, monkeypatch):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = TerminalScreen(app)
        writes = []
        monkeypatch.setattr(screen, "_write", writes.append)
        screen.on_key(KeyEvent("a", "a"))
        screen.on_key(KeyEvent("enter"))
        screen.on_key(KeyEvent("backspace"))
        screen.on_key(KeyEvent("c", "c", ctrl=True))
        screen.on_key(KeyEvent("up"))
        assert writes == [b"a", b"\r", b"\x7f", b"\x03", b"\x1b[A"]
    finally:
        app.shutdown()


def test_terminal_ansi_and_line_buffering(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = TerminalScreen(app)
        screen._feed(b"\x1b[31mhello\x1b[0m\nworld")
        assert screen.lines[-1] == "hello"
        assert screen.current == "world"
        screen._feed(b"!\n")
        assert screen.lines[-1] == "world!"
        screen._feed(b"\x1b[2Jfresh")
        assert screen.lines == []
        assert screen.current == "fresh"
    finally:
        app.shutdown()


def test_terminal_handles_crlf_and_lone_carriage_return(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = TerminalScreen(app)
        screen._feed(b"progress 10%\rprogress 90%\r\n")
        assert screen.lines[-1] == "progress 90%"
        assert screen.current == ""
        screen._feed(b"caf\xc3")
        screen._feed(b"\xa9\n")
        assert screen.lines[-1] == "caf\xe9"
    finally:
        app.shutdown()


def test_terminal_scrollback_keys(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        screen = TerminalScreen(app)
        screen.lines = [f"line {i}" for i in range(40)]
        assert screen.on_key(KeyEvent("up", ctrl=True))
        assert screen.scroll == 3
        screen.on_key(KeyEvent("up", ctrl=True))
        assert screen.scroll == 6
        screen.on_key(KeyEvent("down", ctrl=True))
        assert screen.scroll == 3
        # A normal key returns the view to the live bottom.
        screen.on_key(KeyEvent("a", "a"))
        assert screen.scroll == 0
    finally:
        app.shutdown()
