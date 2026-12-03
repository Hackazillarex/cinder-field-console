"""Home dashboard: status strip, safety banner and the module grid."""

from __future__ import annotations

from .. import theme
from ..ui.canvas import Canvas
from ..ui.widgets import draw_bottom_bar, draw_top_bar
from .base import Screen

COLS = 4

MODULES = [
    ("wifi", "Wi-Fi", "wifi", "passive scan"),
    ("bluetooth", "Bluetooth", "bt", "recon"),
    ("recon", "Recon", "net", "APs + clients"),
    ("lora", "LoRa", "net", "APRS"),
    ("rfops", "RF Ops", "net", "2 field tools"),
    ("zerodesk", "ZeroDesk", "code", "browser"),
    ("apps", "Apps", "code", "installed"),
    ("store", "Store", "net", "install"),
    ("planes", "Planes", "net", "aircraft"),
    ("net", "Network", "net", "tools"),
    ("terminal", "Terminal", "code", "kali bash"),
    ("payloads", "Payloads", "code", "python"),
    ("ir", "Infrared", "ir", "LIRC"),
    ("usb", "USB", "usb", "serial"),
    ("gpio", "GPIO", "gpio", "read-only"),
    ("media", "Media", "media", "media"),
    ("logs", "Logs", "logs", "session"),
    ("system", "System", "shield", "status"),
    ("settings", "Settings", "settings", "policy"),
    ("help", "Help", "help", "recovery"),
]


class HomeScreen(Screen):
    title = "Dashboard"
    breadcrumb = "Home"

    def __init__(self, app):
        super().__init__(app)
        self.index = 0
        self.right_hint = f"{len(MODULES)} modules"

    def hints(self):
        return [("arrows", "Move"), ("enter", "Open"), ("t", "Terminal"), ("s", "Search")]

    def on_enter(self) -> None:
        self.app.update_rf_state()

    def on_key(self, event) -> bool:
        cols = COLS
        if event.key == "left":
            self.index = (self.index - 1) % len(MODULES)
        elif event.key == "right":
            self.index = (self.index + 1) % len(MODULES)
        elif event.key == "up":
            self.index = (self.index - cols) % len(MODULES)
        elif event.key == "down":
            self.index = (self.index + cols) % len(MODULES)
        elif event.key in ("enter", "space"):
            self.open(self.index)
        elif event.key in ("s", "/"):
            from .search import SearchScreen
            self.app.push(SearchScreen(self.app))
        elif event.key == "t":
            from .terminal import TerminalScreen
            self.app.push(TerminalScreen(self.app))
        elif event.key in ("?", "help"):
            from .base import HelpScreen
            self.app.push(HelpScreen(self.app))
        elif event.key == "esc":
            self._power_menu()
        elif event.key == "f10":
            self.app.system_action("restart")
        else:
            return False
        self.app.invalidate()
        return True

    def open(self, index: int) -> None:
        key = MODULES[index][0]
        screen = _make_screen(self.app, key)
        if screen is not None:
            self.app.push(screen)

    def _power_menu(self) -> None:
        items = [
            ("Restart CINDER", "reload the interface", lambda: self.app.system_action("restart")),
            ("Reboot", "restart the device", lambda: self.app.system_action("reboot")),
            ("Power off", "halt safely", lambda: self.app.system_action("poweroff")),
        ]
        from .base import ListScreen
        from ..ui.widgets import MenuItem

        class PowerScreen(ListScreen):
            title = "Session"
            breadcrumb = "Session"

            def __init__(self, app):
                super().__init__(app)
                self.set_items([MenuItem(label=a, detail=b) for a, b, _ in items])
                self.on_activate = lambda item: dict((a, c) for a, _, c in items)[item.label]()

            def hints(self):
                return [("up/down", "Move"), ("enter", "Select"), ("esc", "Back")]

        self.app.push(PowerScreen(self.app))

    def draw(self, c: Canvas) -> None:
        draw_top_bar(c, self.app, self)
        # status strip
        c.text((theme.PAD, theme.CONTENT_TOP + 2), "FIELD CONSOLE", theme.SMALL_FONT,
               theme.ACCENT, bold=True)
        c.text((theme.WIDTH - theme.PAD, theme.CONTENT_TOP + 2),
               self.app.paths.app.name.upper() if self.app.paths.app.name else "CINDER",
               theme.SMALL_FONT, theme.TEXT_FAINT, anchor="ra")
        scope_state = "scope on" if self.app.scope.enabled else "scope off"
        line2 = (f"BAT {self.app.battery_text() or '--'}     "
                 f"{self.app.storage_text()}     {scope_state}")
        c.text((theme.PAD, theme.CONTENT_TOP + 14),
               c.fit(line2, theme.WIDTH - 2 * theme.PAD, theme.SMALL_FONT),
               theme.SMALL_FONT, theme.TEXT_DIM)
        # grid
        cols = COLS
        gap = 2
        tile_w = (theme.WIDTH - 2 * theme.PAD - gap * (cols - 1)) // cols
        tile_h = 19
        top = theme.CONTENT_TOP + 25
        for i, (key, label, icon, sub) in enumerate(MODULES):
            row, col = divmod(i, cols)
            in_row = min(cols, len(MODULES) - row * cols)
            offset = (cols - in_row) * (tile_w + gap) // 2
            x = theme.PAD + offset + col * (tile_w + gap)
            y = top + row * (tile_h + gap)
            selected = i == self.index
            c.rect((x, y, x + tile_w, y + tile_h),
                   fill=theme.PANEL_HI if selected else theme.PANEL,
                   outline=theme.ACCENT if selected else theme.LINE_SOFT)
            if selected:
                c.rect((x, y, x + 3, y + tile_h), fill=theme.ACCENT)
            c.icon(icon, x + 5, y + 4, theme.ACCENT if selected else theme.TEXT_DIM, 12)
            c.text((x + 21, y + 5), c.fit(label, tile_w - 24, 9, bold=True), 9,
                   theme.TEXT if selected else theme.TEXT_DIM, bold=selected, anchor="lm")
            status = self._module_status(key, sub)
            c.text((x + 21, y + 13), c.fit(status, tile_w - 24, 8),
                   8, theme.status_colour(self._module_colour(key)), anchor="lm")
        draw_bottom_bar(c, self, self.right_hint)

    def _module_status(self, key: str, fallback: str) -> str:
        if key == "help":
            return "recovery"
        if key == "settings":
            return "policy"
        if key == "logs":
            return "session"
        if key == "recon":
            scanner = getattr(self.app, "recon_scanner", None)
            if scanner is None:
                return "start recon"
            snap = scanner.snapshot()
            return f"{len(snap['aps'])}a {len(snap['clients'])}c"
        if key == "lora":
            session = getattr(self.app, "lora_session", None)
            if session is not None and session.running:
                status = session.status()
                return f"{status['rx']} rx" if status["rx"] else "APRS"
            cap = self.app.caps.get("lora")
            if cap is not None and cap.status == "degraded":
                return "cap missing"
            return "APRS" if cap is None or cap.ok else "unavailable"
        if key == "rfops":
            tracker = getattr(self.app, "tracker_monitor", None)
            survey = getattr(self.app, "rfsurvey_session", None)
            if tracker is not None and tracker.running:
                return "tracking"
            if survey is not None and survey.running:
                return "surveying"
            return "2 tools"
        if key == "zerodesk":
            from ..hardware import zerodesk
            if self.app.sim:
                return "simulator"
            if not zerodesk.installed():
                return "not installed"
            return "running" if zerodesk.active() else "stopped"
        if key == "apps":
            from ..hardware import apps
            cached = getattr(self, "_apps_count", None)
            if cached is None:
                cached = len(apps.installed_apps())
                self._apps_count = cached
            return f"{cached} apps"
        if key == "store":
            return "browser"
        if key == "planes":
            from ..hardware import apps
            cached = getattr(self, "_planes_installed", None)
            if cached is None:
                cached = any("planes" in app.name.lower()
                             for app in apps.installed_apps())
                self._planes_installed = cached
            return "installed" if cached else "not installed"
        if key == "terminal":
            return "kali bash"
        if key == "system":
            return "caps"
        if key == "media":
            camera = self.app.caps.get("camera")
            audio = self.app.caps.get("audio")
            if camera and audio and camera.ok and audio.ok:
                return "ready"
            if camera and not camera.ok and audio and audio.ok:
                return "audio"
            if audio and not audio.ok and camera and camera.ok:
                return "camera"
            if camera and not camera.ok and audio and not audio.ok:
                return "unavailable"
            return fallback
        if key == "payloads":
            try:
                from ..payloads.store import PayloadStore
                count = len(PayloadStore(self.app.paths).scan())
                return f"{count} items"
            except Exception:
                return fallback
        if key == "ir":
            ir = self.app.caps.get("ir")
            if ir is not None and ir.status == "degraded":
                return "receive"
        cap = self.app.caps.get(key)
        if cap is None:
            return fallback
        if not cap.ok:
            return "unavailable"
        if cap.status == "verified":
            return "verified"
        if cap.status == "degraded":
            return "partial"
        if cap.status == "unverified":
            return "unverified"
        if cap.status == "ready":
            return "ready"
        return fallback

    def _module_colour(self, key: str) -> str:
        cap = self.app.caps.get(key)
        if cap is None:
            return "available"
        return cap.status


def _make_screen(app, key: str):
    if key == "wifi":
        from .wifi import WifiScreen
        return WifiScreen(app)
    if key == "bluetooth":
        from .bluetooth import BluetoothScreen
        return BluetoothScreen(app)
    if key == "recon":
        from .recon import ReconScreen
        return ReconScreen(app)
    if key == "lora":
        from .lora import LoraScreen
        return LoraScreen(app)
    if key == "rfops":
        from .rfops import RFOpsScreen
        return RFOpsScreen(app)
    if key == "zerodesk":
        from .zerodesk import ZeroDeskScreen
        return ZeroDeskScreen(app)
    if key == "apps":
        from .apps import AppsScreen
        return AppsScreen(app)
    if key == "store":
        from .apps import StoreScreen
        return StoreScreen(app)
    if key == "planes":
        from ..hardware import apps as app_store
        from .apps import AppDetailScreen
        from .base import TextScreen
        entry = next((row for row in app_store.installed_apps()
                      if "planes" in row.name.lower()), None)
        if entry is None:
            return TextScreen(app, "Planes Overhead", [
                "# not installed",
                "Install Planes Overhead from the Store.",
                "It is a live ADS-B radar with routes and alerts.",
            ], "Planes")
        return AppDetailScreen(app, entry)
    if key == "net":
        from .network import NetworkScreen
        return NetworkScreen(app)
    if key == "terminal":
        from .terminal import TerminalScreen
        return TerminalScreen(app)
    if key == "payloads":
        from .payloads import PayloadsScreen
        return PayloadsScreen(app)
    if key == "ir":
        from .ir import IRScreen
        return IRScreen(app)
    if key == "usb":
        from .usb import USBScreen
        return USBScreen(app)
    if key == "gpio":
        from .gpio import GPIOScreen
        return GPIOScreen(app)
    if key == "media":
        from .media import MediaScreen
        return MediaScreen(app)
    if key == "logs":
        from .logs import LogsScreen
        return LogsScreen(app)
    if key == "system":
        from .system_screen import SystemScreen
        return SystemScreen(app)
    if key == "settings":
        from .settings import SettingsScreen
        return SettingsScreen(app)
    if key == "help":
        from .recovery import RecoveryScreen
        return RecoveryScreen(app)
    return None
