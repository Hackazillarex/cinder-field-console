"""Screen construction and 320x170 rendering smoke tests."""

from __future__ import annotations


import pytest

from cinder import theme
from cinder.app import App
from cinder.screens.home import MODULES, HomeScreen, _make_screen


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    data = tmp_path_factory.mktemp("cinder-data")
    instance = App(sim=True, data_dir=data)
    yield instance
    instance.shutdown()


def test_home_renders(app):
    app.replace_root(HomeScreen(app))
    app.draw()
    assert app.canvas.image.size == (theme.WIDTH, theme.HEIGHT)
    assert app.display.last is not None


@pytest.mark.parametrize("key", [m[0] for m in MODULES if m[0] != "help"])
def test_every_module_constructs_and_draws(app, key):
    app.replace_root(HomeScreen(app))
    screen = _make_screen(app, key)
    assert screen is not None, key
    app.push(screen)
    app.draw()
    assert app.canvas.image.size == (theme.WIDTH, theme.HEIGHT)
    app.pop()
    app.draw()


def test_recovery_screen_draws(app):
    from cinder.screens.recovery import RecoveryScreen
    app.replace_root(HomeScreen(app))
    app.push(RecoveryScreen(app))
    app.draw()
    assert app.canvas.image.size == (theme.WIDTH, theme.HEIGHT)
    app.pop()


def test_help_draws(app):
    from cinder.screens.base import HelpScreen
    app.replace_root(HomeScreen(app))
    app.push(HelpScreen(app))
    app.draw()
    app.pop()


def test_updates_screen_draws(app):
    from cinder.screens.system_screen import UpdatesScreen
    app.replace_root(HomeScreen(app))
    app.push(UpdatesScreen(app))
    app.draw()
    assert app.canvas.image.size == (theme.WIDTH, theme.HEIGHT)
    app.pop()


def test_capability_screen_lists_every_probe(app):
    from cinder.screens.system_screen import CapabilityScreen
    app.replace_root(HomeScreen(app))
    screen = CapabilityScreen(app)
    app.push(screen)
    app.draw()
    assert len(screen.all_items) == len(app.caps)
    assert app.canvas.image.size == (theme.WIDTH, theme.HEIGHT)
    app.pop()


def test_type_scale_and_home_carousel_fit_the_panel():
    assert theme.BODY_FONT >= 11
    assert theme.TITLE_FONT >= 16
    assert theme.SMALL_FONT >= 9
    assert theme.ROW_H >= 19
    # One large centre card and a segmented position strip below it.
    from cinder.screens.home import (CAROUSEL_CY, CATEGORY_ORDER, CENTER_H,
                                     INDICATOR_Y)
    top = CAROUSEL_CY - CENTER_H // 2
    bottom = CAROUSEL_CY + CENTER_H // 2
    assert top > theme.CONTENT_TOP
    assert bottom < INDICATOR_Y
    assert INDICATOR_Y + 6 <= theme.CONTENT_BOTTOM
    assert len(CATEGORY_ORDER) == 4
    assert all(row[4] in CATEGORY_ORDER for row in MODULES)
    assert {row[4] for row in MODULES} == set(CATEGORY_ORDER)


def test_proportional_and_mono_faces_measure_differently(app):
    wide = app.canvas.text_width("mmmmmmmmmm", theme.BODY_FONT)
    mono = app.canvas.text_width("mmmmmmmmmm", theme.BODY_FONT, mono=True)
    assert wide != mono
    fitted = app.canvas.fit("a very long menu label that must shorten", 90, theme.BODY_FONT)
    assert app.canvas.text_width(fitted, theme.BODY_FONT) <= 90


def test_live_scan_screen_renders_sim(app):
    from cinder.screens.wifi import WifiLiveScanScreen
    app.replace_root(HomeScreen(app))
    screen = WifiLiveScanScreen(app)
    app.push(screen)
    app.draw()
    assert screen.scanner is None  # simulator: no background thread
    assert len(screen._entries) == 4
    assert app.canvas.image.size == (theme.WIDTH, theme.HEIGHT)
    app.pop()


def test_start_screen_wifi_boots_into_wifi(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.settings.start_screen = "wifi"
        app.push_initial()
        assert type(app.screen).__name__ == "WifiScreen"
        app.pop()
        assert type(app.screen).__name__ == "HomeScreen"
    finally:
        app.shutdown()


def test_start_screen_defaults_to_home(tmp_path):
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.push_initial()
        assert type(app.screen).__name__ == "HomeScreen"
    finally:
        app.shutdown()


def test_home_navigation_changes_selection(app):
    screen = HomeScreen(app)
    app.replace_root(screen)
    assert screen.category == 0
    assert screen.local_index == 0
    assert screen.index == screen.current_deck()[0]
    from cinder.input.keys import KeyEvent
    assert screen.on_key(KeyEvent("right"))
    assert screen.local_index == 1
    assert screen.index == screen.current_deck()[1]
    # Down changes category and resets to that category's first card.
    assert screen.on_key(KeyEvent("down"))
    assert screen.category == 1
    assert screen.local_index == 0
    assert screen.index == screen.current_deck()[0]
    # Up returns to the first category.
    assert screen.on_key(KeyEvent("up"))
    assert screen.category == 0
    # Left wraps inside the current category and animates.
    screen.on_key(KeyEvent("left"))
    last = len(screen.current_deck()) - 1
    assert screen.local_index == last
    for _ in range(40):
        screen.on_tick(0.0)
    assert abs(screen.visual_index - float(last)) < 0.05
    # Direct selection is used by the screenshot renderer.
    screen.select_key("payloads")
    assert screen.category_key == "tools"
    assert MODULES[screen.index][0] == "payloads"
