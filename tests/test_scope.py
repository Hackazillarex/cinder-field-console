"""Scope policy tests -- no network access required."""

from __future__ import annotations


from cinder.safety import ScopeGuard


def test_ip_inside_allowlist():
    guard = ScopeGuard(True, ["10.0.0.0/8", "192.168.0.0/16"])
    assert guard.check("10.1.2.3").allowed
    assert guard.check("192.168.50.9").allowed


def test_ip_outside_allowlist():
    guard = ScopeGuard(True, ["10.0.0.0/8"])
    decision = guard.check("203.0.113.5")
    assert not decision.allowed
    assert "outside" in decision.reason


def test_empty_and_invalid_targets():
    guard = ScopeGuard(True, ["10.0.0.0/8"])
    assert not guard.check("").allowed
    assert not guard.check("not a host!").allowed


def test_disabled_scope_allows_but_still_reports_off():
    guard = ScopeGuard(False, ["10.0.0.0/8"])
    decision = guard.check("203.0.113.5")
    assert decision.allowed
    assert "off" in decision.reason
    # An empty target is still invalid even with enforcement off.
    assert not guard.check("").allowed


def test_explicit_host_allow(tmp_path):
    guard = ScopeGuard(True, ["device.local"])
    # Explicit host entries are matched before resolution.
    assert guard.check("device.local").allowed
    assert guard.check("DEVICE.LOCAL").allowed


def test_settings_scope_toggle_persists_and_applies(tmp_path):
    from cinder.app import App
    from cinder.config import load_settings
    from cinder.screens.dialogs import DialogScreen
    from cinder.screens.home import HomeScreen
    from cinder.screens.settings import SettingsScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.replace_root(HomeScreen(app))
        screen = SettingsScreen(app)
        app.push(screen)

        item = next(i for i in screen.all_items if i.label == "Scope enforcement")
        assert item.detail == "on"
        screen.on_activate(item)

        assert app.settings.scope_enabled is False
        assert app.scope.enabled is False
        assert load_settings(app.paths).scope_enabled is False
        assert app.toast_text == "scope OFF"
        item = next(i for i in screen.all_items if i.label == "Scope enforcement")
        assert item.detail == "off"

        # With enforcement off, an out-of-scope target is allowed but still
        # goes through the ordinary confirmation dialog.
        called = []
        assert app.require_active("203.0.113.9", "test", lambda: called.append(True))
        assert isinstance(app.screen, DialogScreen)
        assert called == []

        screen.on_activate(item)
        assert app.settings.scope_enabled is True
        assert app.scope.enabled is True
        assert load_settings(app.paths).scope_enabled is True
        assert not app.require_active("203.0.113.9", "test", lambda: None)
    finally:
        app.shutdown()
