"""Settings: appearance, policy, scope and limits."""

from __future__ import annotations

from dataclasses import asdict

from ..config import Settings, save_settings
from ..safety import ScopeGuard
from ..version import CODENAME, BUILD_DATE, __version__
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen

ACCENTS = ["teal", "acid", "amber"]


class SettingsScreen(ListScreen):
    title = "Settings"
    breadcrumb = "Settings"
    subtitle = "Saved locally. Scope is a safety control."

    def on_enter(self) -> None:
        self._build()

    def _build(self) -> None:
        s = self.app.settings
        current_theme = getattr(getattr(self.app, "theme", None), "info", None)
        theme_name = current_theme.display_name if current_theme is not None else s.theme
        accent_detail = s.accent if s.theme == "cinder-default" else "theme palette"
        items = [
            MenuItem("Theme", theme_name, status="available", icon="settings"),
            MenuItem("Accent colour", accent_detail, status="available", icon="settings"),
            MenuItem("Clock in status bar", _onoff(s.show_clock), status="available", icon="clock"),
            MenuItem("Reduced motion", _onoff(s.reduced_motion), status="available", icon="settings"),
            MenuItem("Start screen", s.start_screen, status="available", icon="wifi"),
            MenuItem("Update URL", s.update_url or "not set", status="available", icon="net"),
            MenuItem("Scope enforcement", _onoff(s.scope_enabled), status="available", icon="shield"),
            MenuItem("Scope allowlist", f"{len(s.scope_allow)} entries", status="available", icon="shield"),
            MenuItem("Payload timeout", f"{s.payload_timeout_default}s", status="available", icon="code"),
            MenuItem("Payload memory", f"{s.payload_memory_mb} MiB", status="available", icon="code"),
            MenuItem("Log retention", f"{s.log_retention_days} days", status="available", icon="logs"),
            MenuItem("Reset to defaults", "confirmed", status="available", icon="delete"),
            MenuItem("About CINDER", __version__, status="available", icon="help"),
        ]
        self.set_items(items, keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    # ------------------------------------------------------------------
    def on_activate(self, item: MenuItem) -> None:
        s = self.app.settings
        if item.label == "Theme":
            self.app.push(ThemePickerScreen(self.app))
        elif item.label == "Accent colour":
            if s.theme != "cinder-default":
                self.app.toast("this theme controls its own accent")
                return
            s.accent = ACCENTS[(ACCENTS.index(s.accent) + 1) % len(ACCENTS)] \
                if s.accent in ACCENTS else ACCENTS[0]
            self._apply()
        elif item.label == "Clock in status bar":
            s.show_clock = not s.show_clock
            self._apply()
        elif item.label == "Reduced motion":
            s.reduced_motion = not s.reduced_motion
            self._apply()
        elif item.label == "Start screen":
            s.start_screen = "wifi" if s.start_screen != "wifi" else "home"
            self._apply()
        elif item.label == "Update URL":
            self.app.prompt("Update URL", "HTTPS base URL of the release feed",
                            s.update_url, self._set_update_url, max_len=200)
        elif item.label == "Scope enforcement":
            s.scope_enabled = not s.scope_enabled
            self._apply()
            self.app.toast("scope ON" if s.scope_enabled else "scope OFF")
        elif item.label == "Scope allowlist":
            self.app.prompt("Scope allowlist", "Comma-separated CIDR or hosts",
                            ", ".join(s.scope_allow), self._set_allow, max_len=300)
        elif item.label == "Payload timeout":
            self.app.prompt("Payload timeout", "Seconds (5-600)",
                            str(s.payload_timeout_default), self._set_timeout)
        elif item.label == "Payload memory":
            self.app.prompt("Payload memory", "MiB (64-1024)",
                            str(s.payload_memory_mb), self._set_memory)
        elif item.label == "Log retention":
            self.app.prompt("Log retention", "Days (1-365)",
                            str(s.log_retention_days), self._set_retention)
        elif item.label == "Reset to defaults":
            self.app.confirm("Reset settings", "Restore every setting to its default?",
                             "Reset", self._reset, danger=True, confirm_key="RESET")
        elif item.label == "About CINDER":
            self._about()

    # ------------------------------------------------------------------
    def _set_allow(self, text: str) -> None:
        entries = [part.strip() for part in text.split(",") if part.strip()]
        if not entries:
            self.app.toast("Allowlist cannot be empty")
            return
        self.app.settings.scope_allow = entries
        self._apply()

    def _set_update_url(self, text: str) -> None:
        value = text.strip().rstrip("/")
        if value and not value.startswith(("https://", "http://")):
            self.app.toast("Use an http(s) URL")
            return
        self.app.settings.update_url = value
        self._apply()

    def _set_timeout(self, text: str) -> None:
        self._set_int(text, 5, 600, "payload_timeout_default")

    def _set_memory(self, text: str) -> None:
        self._set_int(text, 64, 1024, "payload_memory_mb")

    def _set_retention(self, text: str) -> None:
        self._set_int(text, 1, 365, "log_retention_days")

    def _set_int(self, text: str, low: int, high: int, field: str) -> None:
        try:
            value = int(text.strip())
        except ValueError:
            self.app.toast("Enter a whole number")
            return
        if not low <= value <= high:
            self.app.toast(f"Range is {low}-{high}")
            return
        setattr(self.app.settings, field, value)
        self._apply()

    def _reset(self) -> None:
        defaults = Settings()
        for key, value in asdict(defaults).items():
            setattr(self.app.settings, key, value)
        self._apply()
        self.app.toast("settings reset")

    def _apply(self) -> None:
        save_settings(self.app.paths, self.app.settings)
        self.app.scope = ScopeGuard(self.app.settings.scope_enabled,
                                    self.app.settings.scope_allow)
        self.app._apply_theme()
        self.app.log.event("settings", "changed", **{
            k: getattr(self.app.settings, k)
            for k in ("theme", "accent", "show_clock", "scope_enabled",
                      "payload_timeout_default", "payload_memory_mb", "log_retention_days")
        })
        self._build()
        self.app.invalidate()

    def _about(self) -> None:
        self.app.push(TextScreen(self.app, "About", [
            f"# CINDER {__version__}",
            f"codename   {CODENAME}",
            f"build      {BUILD_DATE}",
            "",
            "An independent handheld field console",
            "for the M5Stack CardputerZero.",
            "",
            "# posture",
            "Passive by default, scope-checked",
            "active probes, local logs only.",
            "",
            "# notice",
            "Physical hardware paths are not yet",
            "tested on a device.  See",
            "docs/compatibility.md for the exact",
            "status of every module.",
        ], "Settings / About"))


class ThemePickerScreen(ListScreen):
    title = "Themes"
    breadcrumb = "Settings / Themes"
    subtitle = "Pager-style theme folders from the device or the built-in pack."

    def on_enter(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        from ..theming import discover_themes
        themes = discover_themes(self.app.paths)
        items = []
        for info in themes:
            current = info.name == self.app.settings.theme
            status = "current" if current else ("built-in" if info.builtin else "user")
            detail = "current" if current else info.detail
            items.append(MenuItem(info.display_name, detail, status=status,
                                  icon="settings", data=info))
        if not items:
            items.append(MenuItem("No themes", "add one under /var/lib/cinder/themes",
                                  status="unavailable", icon="settings"))
        self.set_items(items, keep=False)
        for index, item in enumerate(items):
            if item.data is not None and item.data.name == self.app.settings.theme:
                self.menu.index = index
                break
        self.app.invalidate()

    def hints(self):
        return [("up/down", "Move"), ("enter", "Apply"), ("r", "Rescan"), ("esc", "Back")]

    def on_key(self, event) -> bool:
        if event.key == "r":
            self.refresh()
            return True
        return super().on_key(event)

    def on_activate(self, item: MenuItem) -> None:
        if item.data is None:
            return
        self.app.settings.theme = item.data.name
        save_settings(self.app.paths, self.app.settings)
        self.app.reload_theme()
        applied = getattr(getattr(self.app, "theme", None), "info", None)
        if applied is not None and applied.name == item.data.name:
            self.app.toast(f"theme: {applied.display_name}")
        else:
            self.app.toast("theme failed to load; using fallback")
        self.refresh()
        self.app.invalidate()


def _onoff(value: bool) -> str:
    return "on" if value else "off"
