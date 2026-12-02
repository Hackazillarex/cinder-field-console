"""Sym layer: physical scan-code mapping and tap/hold/lock behaviour."""

from __future__ import annotations

from cinder.app import App
from cinder.input.keys import (
    BASE_SCAN,
    SYM_SCAN,
    KeyEvent,
    SymLayer,
    symbol_for_scan,
)
from cinder.screens.dialogs import PromptScreen

COMMON = set("!@#$%^&*()_+-=[]{}|\\:;\"'<>,.?/~`")


def test_symbol_table_covers_common_punctuation():
    produced = set(SYM_SCAN.values())
    assert COMMON <= produced, sorted(COMMON - produced)
    # Every symbol key must be a real physical key with a base legend.
    assert set(SYM_SCAN) <= set(BASE_SCAN)


def test_number_row_is_shifted_punctuation():
    assert [symbol_for_scan(scan) for scan in (68, 0, 1, 2, 3, 4, 5, 6, 7, 8)] == [
        "!", "@", "#", "$", "%", "^", "&", "*", "(", ")",
    ]


def test_symbols_match_the_printed_keycaps():
    # QWERTY row.
    assert [symbol_for_scan(scan) for scan in range(16, 26)] == [
        "~", "`", "_", "-", "+", "=", "[", "]", "{", "}",
    ]
    # Home row.
    assert [symbol_for_scan(scan) for scan in (32, 33, 34, 36, 37, 38, 39, 40)] == [
        ";", ":", ",", '"', "<", ">", "\\", "|",
    ]
    # Bottom row.
    assert symbol_for_scan(53) == "'"
    assert symbol_for_scan(54) == "."
    assert symbol_for_scan(55) == "/"
    assert symbol_for_scan(56) == "?"


def test_tap_arms_one_shot_and_is_spent_on_key_release():
    sym = SymLayer()
    sym.handle(1, 0.00)
    sym.handle(0, 0.10)
    assert sym.active and not sym.locked
    sym.consume_on_release()
    assert not sym.active and not sym.locked


def test_hold_is_active_while_down_then_clears():
    sym = SymLayer()
    sym.handle(1, 0.00)
    sym.handle(0, 0.50)
    assert not sym.active


def test_double_tap_locks_and_a_single_tap_cancels():
    sym = SymLayer()
    sym.handle(1, 0.00)
    sym.handle(0, 0.10)
    sym.handle(1, 0.20)
    sym.handle(0, 0.30)
    assert sym.active and sym.locked
    sym.consume_on_release()
    assert sym.active and sym.locked
    sym.handle(1, 1.00)
    sym.handle(0, 1.10)
    assert not sym.active and not sym.locked


def test_synthetic_driver_release_does_not_clear_one_shot():
    sym = SymLayer()
    sym.handle(1, 0.00)
    sym.handle(0, 0.10)
    # The driver emits an extra KEY_SYM release when a layer exits.
    sym.handle(0, 0.20)
    assert sym.active


def test_prompt_accepts_a_symbol_event(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        prompt = PromptScreen(app, "Name", "Value", initial="a")
        prompt.on_key(prompt.normalize_key(KeyEvent("sym:#", "#")))
        assert prompt.text == "a#"
    finally:
        app.shutdown()
