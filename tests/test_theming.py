"""Pager-style Cinder theme folder, palette and rendering tests."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from cinder import theme as theme_module
from cinder.theming import (discover_themes, load_theme, status_context,
                            status_states)


@pytest.fixture(autouse=True)
def restore_palette():
    yield
    theme_module.reset_palette()


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_discover_builtin_themes_and_palette():
    paths = SimpleNamespace(app=Path("."), data=Path("/tmp/opencode/cinder-theme-test"))
    themes = discover_themes(paths)
    names = {row.name for row in themes}
    assert {"cinder-default", "pager-amber"} <= names

    theme = load_theme(paths, "pager-amber")
    assert theme.info.display_name == "Pager Amber"
    assert theme.color("accent") == (255, 176, 0)
    assert theme.color("ACCENT") == (255, 176, 0)
    assert theme.home_style["carousel"]["center_width"] == 164
    assert theme.dashboard["background"]["layers"]


def test_palette_apply_and_reset():
    original = (theme_module.ACCENT, theme_module.BG)
    try:
        theme_module.apply_palette({"accent": (1, 2, 3), "bg": (4, 5, 6)})
        assert theme_module.ACCENT == (1, 2, 3)
        assert theme_module.BG == (4, 5, 6)
        theme_module.reset_palette()
        assert (theme_module.ACCENT, theme_module.BG) == original
    finally:
        theme_module.reset_palette()


def test_theme_screens_load_and_render(tmp_path):
    from cinder.app import App
    from cinder.screens.home import HomeScreen
    from cinder.screens.settings import ThemePickerScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        assert app.theme is not None
        assert app.theme.info.name == "cinder-default"
        assert app.theme.errors == []

        home = HomeScreen(app)
        app.replace_root(home)
        app.draw()
        assert home.center_w == 164
        assert app.canvas.image.size == (320, 170)

        app.settings.theme = "pager-amber"
        app.reload_theme()
        assert app.theme is not None
        assert app.theme.info.name == "pager-amber"
        assert theme_module.ACCENT == (255, 176, 0)
        app.draw()

        picker = ThemePickerScreen(app)
        app.push(picker)
        app.draw()
        labels = [item.label for item in picker.all_items]
        assert "Cinder Default" in labels
        assert "Pager Amber" in labels
        amber = next(item for item in picker.all_items if item.label == "Pager Amber")
        picker.on_activate(amber)
        assert app.settings.theme == "pager-amber"
        assert app.theme is not None
        assert app.theme.info.name == "pager-amber"
        app.pop()
    finally:
        app.shutdown()
        theme_module.reset_palette()


def test_custom_user_theme_loads(tmp_path):
    data = tmp_path / "data"
    theme_root = data / "themes" / "my-theme"
    write_json(theme_root / "theme.json", {
        "theme_name": "My Theme",
        "author": "Tester",
        "theme_version": "2.0",
        "theme_framework_version": "0.1",
        "status_bars": {"default": "components/status_bars/status_bar.json"},
        "generic_menus": {"dashboard_path": "components/dashboards/dashboard.json"},
        "color_palette": {
            "bg": {"r": 1, "g": 2, "b": 3},
            "accent": {"r": 10, "g": 20, "b": 30},
            "text": {"r": 200, "g": 210, "b": 220},
        },
    })
    write_json(theme_root / "components" / "dashboards" / "dashboard.json", {
        "screen_name": "dashboard",
        "background": {"layers": [
            {"rect": [0, 0, 320, 170], "fill_palette": "bg"},
        ]},
        "home": {"carousel": {"center_width": 150, "center_height": 80,
                              "side_width": 50, "side_height": 60,
                              "center_y": 82, "spacing": 115,
                              "indicator_y": 130}},
    })
    write_json(theme_root / "components" / "status_bars" / "status_bar.json", {
        "background": {"layers": [
            {"rect": [0, 0, 320, 19], "fill_palette": "black"},
        ]},
        "status_bar_items": {
            "brand": {"x": 7, "y": 10, "layers": {"default": [
                {"text": "TEST", "text_size": 12, "text_color_palette": "accent",
                 "anchor": "lm"},
            ]}},
        },
    })

    from cinder.app import App
    from cinder.screens.home import HomeScreen

    app = App(sim=True, data_dir=data)
    try:
        app.settings.theme = "my-theme"
        app.reload_theme()
        assert app.theme is not None
        assert app.theme.info.display_name == "My Theme"
        assert app.theme.info.detail == "Tester · v2.0"
        assert theme_module.ACCENT == (10, 20, 30)
        assert theme_module.BG == (1, 2, 3)
        home = HomeScreen(app)
        app.replace_root(home)
        app.draw()
        assert home.center_w == 150
        assert app.theme.errors == []
    finally:
        app.shutdown()
        theme_module.reset_palette()


def test_status_bar_context_and_states():
    app = SimpleNamespace(
        settings=SimpleNamespace(show_clock=True),
        clock_text=lambda: "12:34",
        battery_text=lambda: "12%",
        rf_state="RF STA",
        tx_state="TX 4",
        input=SimpleNamespace(sym_active=True, sym_locked=False),
    )
    screen = SimpleNamespace(breadcrumb="Wi-Fi / Attack Lab")
    context = status_context(app, screen)
    assert context["CLOCK"] == "12:34"
    assert context["BREADCRUMB"] == "WI-FI / ATTACK LAB"
    states = status_states(app)
    assert states["battery"] == "low"
    assert states["rf"] == "on"
    assert states["tx"] == "active"
    assert states["sym"] == "on"
