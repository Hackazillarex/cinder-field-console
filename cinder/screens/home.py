"""Home dashboard: a one-card carousel over the module deck."""

from __future__ import annotations

from .. import theme
from ..ui.canvas import Canvas
from ..ui.widgets import draw_bottom_bar, draw_top_bar
from .base import Screen

CENTER_W = 164
CENTER_H = 86
SIDE_W = 58
SIDE_H = 64
CENTER_X = theme.WIDTH // 2
CAROUSEL_CY = 82
SPACING = 123
INDICATOR_Y = 130

CATEGORY_ORDER = ("field", "network", "tools", "system")
CATEGORY_LABELS = {
    "field": "FIELD",
    "network": "NETWORK",
    "tools": "TOOLS",
    "system": "SYSTEM",
}
CATEGORY_COLOURS = {
    "field": theme.ACCENT,
    "network": theme.BLUE,
    "tools": theme.AMBER,
    "system": theme.ACID,
}

MODULES = [
    # Field
    ("wifi", "Wi-Fi", "wifi", "passive scan", "field"),
    ("bluetooth", "Bluetooth", "bt", "recon", "field"),
    ("recon", "Recon", "net", "APs + clients", "field"),
    ("lora", "LoRa", "net", "APRS", "field"),
    ("rfops", "RF Ops", "net", "2 field tools", "field"),
    ("planes", "Planes", "net", "aircraft", "field"),
    # Network
    ("net", "Network", "net", "tools", "network"),
    ("zerodesk", "ZeroDesk", "code", "browser", "network"),
    ("apps", "Apps", "code", "installed", "network"),
    ("store", "Store", "net", "install", "network"),
    # Tools
    ("terminal", "Terminal", "code", "kali bash", "tools"),
    ("payloads", "Payloads", "code", "python", "tools"),
    ("ir", "Infrared", "ir", "LIRC", "tools"),
    ("usb", "USB", "usb", "serial", "tools"),
    ("gpio", "GPIO", "gpio", "read-only", "tools"),
    ("media", "Media", "media", "media", "tools"),
    # System
    ("logs", "Logs", "logs", "session", "system"),
    ("system", "System", "shield", "status", "system"),
    ("settings", "Settings", "settings", "policy", "system"),
    ("help", "Help", "help", "recovery", "system"),
]


def _mix(first, second, amount: float):
    """Blend two RGB tuples for the carousel depth effect."""
    amount = max(0.0, min(1.0, amount))
    return tuple(int(a + (b - a) * amount) for a, b in zip(first, second))


class HomeScreen(Screen):
    title = "Dashboard"
    breadcrumb = "Home"

    def __init__(self, app):
        super().__init__(app)
        self.decks = {category: [i for i, row in enumerate(MODULES)
                                 if row[4] == category]
                      for category in CATEGORY_ORDER}
        self.category = 0
        self.local_index = 0
        self.visual_index = 0.0
        self.index = self.current_deck()[0]
        self.right_hint = f"{len(self.current_deck())} modules"

    def current_deck(self) -> list[int]:
        return self.decks[CATEGORY_ORDER[self.category]]

    @property
    def category_key(self) -> str:
        return CATEGORY_ORDER[self.category]

    @property
    def category_label(self) -> str:
        return CATEGORY_LABELS[self.category_key]

    @property
    def category_colour(self):
        return CATEGORY_COLOURS[self.category_key]

    def select_key(self, key: str) -> None:
        """Move the carousel to a module key, used by screenshots and tests."""
        for category_index, category in enumerate(CATEGORY_ORDER):
            deck = self.decks[category]
            for local_index, global_index in enumerate(deck):
                if MODULES[global_index][0] == key:
                    self.category = category_index
                    self.local_index = local_index
                    self.visual_index = float(local_index)
                    self.index = global_index
                    return

    def hints(self):
        return [("\u25c0 \u25b6", "Pick"), ("\u25b2 \u25bc", "Category"),
                ("enter", "Open"), ("s", "Search")]

    def on_enter(self) -> None:
        self.app.update_rf_state()

    def on_key(self, event) -> bool:
        if event.key == "left":
            self._move(-1)
        elif event.key == "right":
            self._move(1)
        elif event.key == "up":
            self._change_category(-1)
        elif event.key == "down":
            self._change_category(1)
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

    def _move(self, step: int) -> None:
        deck = self.current_deck()
        self.local_index = (self.local_index + step) % len(deck)
        self.index = deck[self.local_index]

    def _change_category(self, step: int) -> None:
        self.category = (self.category + step) % len(CATEGORY_ORDER)
        self.local_index = 0
        self.visual_index = 0.0
        self.index = self.current_deck()[0]

    def on_tick(self, now: float) -> bool:
        count = len(self.current_deck())
        if count <= 1:
            self.visual_index = float(self.local_index)
            return False
        delta = (self.local_index - self.visual_index + count / 2.0) % count - count / 2.0
        if abs(delta) < 0.02:
            target = float(self.local_index % count)
            if abs(self.visual_index - target) > 1e-6:
                self.visual_index = target
                return True
            return False
        self.visual_index = (self.visual_index + delta * 0.34) % count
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
        y = theme.CONTENT_TOP + 2
        accent = self.category_colour
        c.text((theme.PAD, y), self.category_label, theme.SMALL_FONT, accent,
               bold=True)
        label_w = c.text_width(self.category_label, theme.SMALL_FONT, bold=True)
        c.text((theme.PAD + label_w + 6, y),
               f"{self.category + 1}/{len(CATEGORY_ORDER)}",
               theme.SMALL_FONT, theme.TEXT_FAINT)
        scope = "SCOPE ON" if self.app.scope.enabled else "SCOPE OFF"
        c.text((theme.WIDTH - theme.PAD, y), scope, theme.SMALL_FONT,
               theme.ACID if self.app.scope.enabled else theme.AMBER, anchor="ra")
        c.line((theme.PAD, y + 12, theme.WIDTH - theme.PAD, y + 12),
               fill=theme.LINE_SOFT)
        self._draw_carousel(c)
        self._draw_indicator(c)
        self.right_hint = f"{self.local_index + 1:02d}/{len(self.current_deck())}"
        draw_bottom_bar(c, self, self.right_hint)

    def _draw_carousel(self, c: Canvas) -> None:
        deck = self.current_deck()
        count = len(deck)
        cards = []
        for position, global_index in enumerate(deck):
            delta = (position - self.visual_index) % count
            if delta > count / 2.0:
                delta -= count
            if abs(delta) > 1.35:
                continue
            t = max(0.0, min(1.0, 1.0 - abs(delta)))
            t = t * t * (3.0 - 2.0 * t)
            cards.append((global_index, delta, t))
        for global_index, delta, t in sorted(cards, key=lambda row: row[2]):
            self._draw_card(c, global_index, delta, t)

    def _draw_card(self, c: Canvas, index: int, delta: float, t: float) -> None:
        key, label, icon, sub, _category = MODULES[index]
        accent = self.category_colour
        w = int(round(SIDE_W + (CENTER_W - SIDE_W) * t))
        h = int(round(SIDE_H + (CENTER_H - SIDE_H) * t))
        cx = int(round(CENTER_X + delta * SPACING))
        x0, y0 = cx - w // 2, CAROUSEL_CY - h // 2
        x1, y1 = x0 + w, y0 + h
        fill = _mix(theme.PANEL, theme.PANEL_HI, t)
        outline = _mix(theme.LINE_SOFT, accent, t)
        c.rect((x0, y0, x1, y1), fill=fill, outline=outline,
               width=2 if t > 0.85 else 1)
        c.rect((x0, y0, x0 + 3, y1), fill=_mix(theme.LINE, accent, t))
        status = self._module_status(key, sub)
        status_colour = _mix(theme.TEXT_FAINT,
                             theme.status_colour(self._module_colour(key)), t)
        if w >= 120:
            c.icon(icon, x0 + 12, y0 + 11,
                   _mix(theme.TEXT_DIM, accent, t), 22)
            c.text((x0 + 42, y0 + 17),
                   c.fit(label, max(20, w - 54), 16, bold=True), 16,
                   _mix(theme.TEXT_DIM, theme.TEXT, t), bold=True, anchor="lm")
            c.text((x0 + 12, y0 + 49), c.fit(sub, w - 24, 10), 10,
                   _mix(theme.TEXT_FAINT, theme.TEXT_DIM, t), anchor="lm")
            c.text((x0 + 12, y0 + 65), c.fit(status, w - 38, 9), 9,
                   status_colour, anchor="lm")
            if t > 0.7:
                c.text((x1 - 12, y0 + 65), "\u203a", 14,
                       _mix(theme.TEXT_FAINT, accent, t), anchor="rm")
        else:
            c.icon(icon, cx - 7, y0 + 8,
                   _mix(theme.TEXT_FAINT, accent, t), 14)
            c.text((cx, y0 + 33), c.fit(label, w - 8, 9, bold=True), 9,
                   _mix(theme.TEXT_FAINT, theme.TEXT_DIM, t), bold=True, anchor="ma")
            c.text((cx, y0 + 47), c.fit(status, w - 8, 8), 8,
                   status_colour, anchor="ma")

    def _draw_indicator(self, c: Canvas) -> None:
        count = len(self.current_deck())
        gap = 2
        usable = theme.WIDTH - 2 * theme.PAD
        seg_w = max(6, (usable - gap * (count - 1)) // count)
        total = seg_w * count + gap * (count - 1)
        sx = theme.PAD + (usable - total) // 2
        for i in range(count):
            x = sx + i * (seg_w + gap)
            if i == self.local_index:
                c.rect((x, INDICATOR_Y - 1, x + seg_w, INDICATOR_Y + 5),
                       fill=self.category_colour)
            else:
                c.rect((x, INDICATOR_Y, x + seg_w, INDICATOR_Y + 4),
                       fill=theme.LINE_SOFT)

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
            return "diagnostics"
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
