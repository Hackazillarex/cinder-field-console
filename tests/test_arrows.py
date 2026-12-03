"""No-Fn arrow aliases: navigation moves, text entry still types."""

from __future__ import annotations

from cinder.app import App
from cinder.input.keys import KeyEvent, arrow_alias, text_nav_alias
from cinder.screens.base import ListScreen, TextScreen
from cinder.screens.dialogs import EditorScreen, PromptScreen
from cinder.screens.home import HomeScreen
from cinder.ui.widgets import MenuItem


def make_app(tmp_path):
    return App(sim=True, data_dir=tmp_path / "data")


def test_plain_letters_map_to_arrows():
    assert arrow_alias(KeyEvent("z", "z")).key == "left"
    assert arrow_alias(KeyEvent("x", "x")).key == "down"
    assert arrow_alias(KeyEvent("c", "c")).key == "right"
    assert arrow_alias(KeyEvent("f", "f")).key == "up"
    # Modified chords and real arrows are left alone.
    assert arrow_alias(KeyEvent("z", "z", ctrl=True)).key == "z"
    assert arrow_alias(KeyEvent("z", "Z", shift=True)).key == "z"
    assert arrow_alias(KeyEvent("left")).key == "left"


def test_text_nav_only_uses_alt():
    assert text_nav_alias(KeyEvent("z", "z")).key == "z"
    moved = text_nav_alias(KeyEvent("z", "z", alt=True))
    assert moved.key == "left" and moved.ch == "" and not moved.alt


def test_home_and_list_accept_plain_letter_arrows(tmp_path):
    app = make_app(tmp_path)
    try:
        home = HomeScreen(app)
        app.replace_root(home)
        home.on_key(home.normalize_key(KeyEvent("c", "c")))
        assert home.index == 1
        home.on_key(home.normalize_key(KeyEvent("z", "z")))
        assert home.index == 0
        home.on_key(home.normalize_key(KeyEvent("x", "x")))
        assert home.category == 1
        assert home.index == home.current_deck()[0]
        home.on_key(home.normalize_key(KeyEvent("f", "f")))
        assert home.category == 0
        assert home.index == 0

        listing = ListScreen(app)
        listing.set_items([MenuItem(str(i)) for i in range(4)])
        listing.menu.visible = 4
        listing.on_key(listing.normalize_key(KeyEvent("x", "x")))
        assert listing.menu.index == 1
        listing.on_key(listing.normalize_key(KeyEvent("f", "f")))
        assert listing.menu.index == 0
    finally:
        app.shutdown()


def test_text_screen_scrolls_with_plain_letter_arrows(tmp_path):
    app = make_app(tmp_path)
    try:
        text = TextScreen(app, "Log", [str(i) for i in range(60)])
        text.top = 5
        text.on_key(text.normalize_key(KeyEvent("f", "f")))
        assert text.top == 4
        text.on_key(text.normalize_key(KeyEvent("x", "x")))
        assert text.top == 5
    finally:
        app.shutdown()


def test_prompt_and_editor_keep_letters(tmp_path):
    app = make_app(tmp_path)
    try:
        prompt = PromptScreen(app, "Name", "Value")
        prompt.on_key(prompt.normalize_key(KeyEvent("z", "z")))
        prompt.on_key(prompt.normalize_key(KeyEvent("f", "f")))
        assert prompt.text == "zf" and prompt.cursor == 2
        # Alt turns the same keys into cursor movement without editing text.
        prompt.on_key(prompt.normalize_key(KeyEvent("z", "z", alt=True)))
        assert prompt.text == "zf" and prompt.cursor == 1

        editor = EditorScreen(app, "Edit", "zf", lambda value: None)
        editor.on_key(editor.normalize_key(KeyEvent("z", "z")))
        assert editor.lines[0] == "zzf"
        editor.on_key(editor.normalize_key(KeyEvent("z", "z", alt=True)))
        assert editor.col == 0
    finally:
        app.shutdown()
