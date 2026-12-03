"""RF survey screens: live Wi-Fi/BLE/LoRa signal map with GPS."""

from __future__ import annotations

from .. import theme
from ..hardware import rfsurvey
from ..ui.canvas import Canvas
from ..ui.widgets import MenuItem, draw_bottom_bar, draw_top_bar
from .base import ListScreen, Screen, TextScreen
from .run import run_output


def _session(app) -> rfsurvey.RfSurveySession:
    session = getattr(app, "rfsurvey_session", None)
    if session is None:
        session = rfsurvey.RfSurveySession(
            app.paths, recon=getattr(app, "recon_scanner", None),
            lora=getattr(app, "lora_session", None))
        app.rfsurvey_session = session
    return session


class RfSurveyScreen(ListScreen):
    title = "RF Survey"
    breadcrumb = "RF Ops / Survey"
    subtitle = "GPS-tagged Wi-Fi, BLE and LoRa signal strength."

    def on_enter(self) -> None:
        self._build()

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def _build(self) -> None:
        session = _session(self.app)
        status = session.status()
        running = status["running"]
        sources = status["sources"]
        items = []
        if running:
            items.append(MenuItem(
                "Survey", f"{status['samples']} samples · "
                f"{sum(status['unique'].values())} unique",
                status="available", icon="net", meta={"active": True}))
            items.append(MenuItem(
                "GPS fixes", f"{status['gps']} / {status['samples']}",
                status="available" if status["gps"] else "degraded",
                icon="net"))
            items.append(MenuItem(
                "Sources", _source_text(sources), status="available",
                icon="logs"))
            items.append(MenuItem("Phone GPS QR", "add location from a phone",
                                  status="available" if status["web"].get("running")
                                  else "degraded", icon="ir"))
            items.append(MenuItem("Map / phone UI", "live survey map",
                                  status="available" if status["web"].get("running")
                                  else "degraded", icon="net"))
            items.append(MenuItem("Stop survey", status["file"] or "save + close",
                                  status="available", icon="power"))
        else:
            items.append(MenuItem(
                "Start survey", "Wi-Fi + BLE + GPS",
                status="available", icon="net", meta={"active": True}))
            items.append(MenuItem(
                "Samples", f"{status['samples']} recorded",
                status="available", icon="logs"))
        items += [
            MenuItem("Heatmap", "offline signal map", status="available",
                     icon="net"),
            MenuItem("Channels", "Wi-Fi occupancy", status="available",
                     icon="wifi"),
            MenuItem("Export CSV + GeoJSON",
                     f"{len(rfsurvey.files(self.app.paths))} files",
                     status="available", icon="logs", meta={"active": True}),
            MenuItem("Files", "local surveys", status="available", icon="logs"),
            MenuItem("Diagnostics", "sources + errors", status="available",
                     icon="shield"),
            MenuItem("How it works", "GPS + RSSI", status="available",
                     icon="help"),
        ]
        self.set_items(items, keep=True)

    def on_tick(self, now: float) -> bool:
        if super().on_tick(now):
            return True
        if int(now * 2) != int(getattr(self, "_last", 0) * 2):
            self._last = now
            self._build()
            return True
        return False

    def on_activate(self, item: MenuItem) -> None:
        session = _session(self.app)
        if item.label == "Start survey":
            self.app.require_active(
                "", "Start an RF survey. It performs local Wi-Fi and BLE scans, "
                    "records RSSI with the current GPS fix, and writes a local "
                    "JSONL/CSV/GeoJSON log. Nothing is uploaded.",
                lambda: self._start(session))
        elif item.label == "Phone GPS QR":
            web = session.web
            if web is None:
                self.app.toast("survey web UI is not running")
                return
            from .wardrive import WardriveQRCodeScreen
            self.app.push(WardriveQRCodeScreen(
                self.app, "Survey phone GPS", web.gps_url(),
                "Scan with a phone, allow location, and keep the page open."))
        elif item.label == "Map / phone UI":
            web = session.web
            if web is None:
                self.app.toast("survey web UI is not running")
                return
            from .wardrive import WardriveQRCodeScreen
            self.app.push(WardriveQRCodeScreen(
                self.app, "Survey map", web.map_url(),
                "Scan or open this page for the live RF survey map."))
        elif item.label == "Stop survey":
            session.stop()
            self.app.toast(f"survey stopped: {session.status()['samples']} samples")
            self._build()
        elif item.label == "Heatmap":
            self.app.push(RfSurveyMapScreen(self.app, session))
        elif item.label == "Channels":
            self.app.push(RfSurveyChannelsScreen(self.app, session))
        elif item.label == "Export CSV + GeoJSON":
            if not session.samples:
                self.app.toast("no samples yet")
                return
            self.app.require_active(
                "", "Write the current survey to local CSV and GeoJSON files.",
                lambda: self._export(session))
        elif item.label == "Files":
            self.app.push(TextScreen(self.app, "RF survey files",
                                     _file_lines(self.app), "RF Ops / Survey"))
        elif item.label == "Diagnostics":
            self.app.push(TextScreen(self.app, "RF survey diagnostics",
                                     session.lines(), "RF Ops / Survey"))
        elif item.label == "How it works":
            self.app.push(TextScreen(self.app, "RF survey", _help_lines(),
                                     "RF Ops / Survey / Help"))

    def _start(self, session: rfsurvey.RfSurveySession) -> None:
        ok, message = session.start()
        if not ok:
            self.app.toast(message[:70])
        else:
            self.app.toast("RF survey started")
        self._build()

    def _export(self, session: rfsurvey.RfSurveySession) -> None:
        def work(job):
            paths = session.export(job)
            job.progress(1.0, "done")
            return paths

        run_output(self.app, "RF survey export", work, "RF Ops / Survey",
                   timeout=30)


class RfSurveyMapScreen(Screen):
    title = "RF heatmap"
    breadcrumb = "RF Ops / Survey / Heatmap"

    def __init__(self, app, session: rfsurvey.RfSurveySession):
        super().__init__(app)
        self.session = session

    def hints(self):
        return [("esc", "Back")]

    def on_key(self, event) -> bool:
        if event.key == "esc":
            self.app.back()
            return True
        return False

    def draw(self, c: Canvas) -> None:
        draw_top_bar(c, self.app, self)
        self.draw_header(c)
        x0, y0, x1, y1 = self.body_rect()
        cells = self.session.heatmap(max(8, (x1 - x0) // 2),
                                     max(8, (y1 - y0) // 2))
        if not cells:
            c.text(((x0 + x1) // 2, (y0 + y1) // 2 - 8),
                   "no GPS-tagged samples", theme.BODY_FONT, theme.AMBER,
                   anchor="mm")
            c.text(((x0 + x1) // 2, (y0 + y1) // 2 + 8),
                   "start the survey and get a GPS fix", theme.SMALL_FONT,
                   theme.TEXT_FAINT, anchor="mm")
            draw_bottom_bar(c, self)
            return
        width = max(8, (x1 - x0) // 2)
        height = max(8, (y1 - y0) // 2)
        cell_w = max(1, (x1 - x0) // width)
        cell_h = max(1, (y1 - y0) // height)
        for x, y, intensity in cells:
            colour = _heat(intensity)
            px = x0 + x * cell_w
            py = y0 + y * cell_h
            c.rect((px, py, px + cell_w - 1, py + cell_h - 1), fill=colour)
        count = self.session.status()["samples"]
        c.text((x0, y1 - 1), f"{count} samples", theme.SMALL_FONT,
               theme.TEXT_FAINT, anchor="ls")
        c.text((x1, y1 - 1), "low  ░  high", theme.SMALL_FONT,
               theme.TEXT_FAINT, anchor="rs")
        draw_bottom_bar(c, self)


class RfSurveyChannelsScreen(Screen):
    title = "Wi-Fi channels"
    breadcrumb = "RF Ops / Survey / Channels"

    def __init__(self, app, session: rfsurvey.RfSurveySession):
        super().__init__(app)
        self.session = session

    def hints(self):
        return [("esc", "Back")]

    def on_key(self, event) -> bool:
        if event.key == "esc":
            self.app.back()
            return True
        return False

    def draw(self, c: Canvas) -> None:
        draw_top_bar(c, self.app, self)
        self.draw_header(c)
        x0, y0, x1, y1 = self.body_rect()
        counts = self.session.channel_counts()
        if not counts:
            c.text(((x0 + x1) // 2, (y0 + y1) // 2), "no Wi-Fi samples",
                   theme.BODY_FONT, theme.TEXT_FAINT, anchor="mm")
        else:
            top = max(counts.values())
            row_h = max(9, (y1 - y0) // max(1, len(counts)))
            width = x1 - x0 - 80
            for index, (channel, count) in enumerate(sorted(
                    counts.items(), key=lambda row: row[1],
                    reverse=True)[:10]):
                y = y0 + index * row_h
                c.text((x0, y + 1), c.fit(channel, 34, theme.SMALL_FONT),
                       theme.SMALL_FONT, theme.TEXT, anchor="lm")
                bar = int((count / top) * width) if top else 0
                c.rect((x0 + 38, y + 2, x0 + 38 + bar, y + row_h - 3),
                       fill=theme.ACCENT_DIM)
                c.text((x1, y + 1), str(count), theme.SMALL_FONT,
                       theme.TEXT_DIM, anchor="rm")
        draw_bottom_bar(c, self)


def _heat(intensity: float) -> tuple[int, int, int]:
    intensity = max(0.0, min(1.0, intensity))
    if intensity < 0.5:
        t = intensity / 0.5
        return (int(232 - 70 * t), int(100 + 90 * t), int(90 + 20 * t))
    t = (intensity - 0.5) / 0.5
    return (int(162 - 100 * t), int(190 + 36 * t), int(110 + 84 * t))


def _source_text(sources: dict[str, int]) -> str:
    if not sources:
        return "none yet"
    return " ".join(f"{key}:{value}" for key, value in sorted(sources.items()))


def _file_lines(app) -> list[str]:
    rows = rfsurvey.files(app.paths)
    if not rows:
        return ["No surveys yet.", "Start an RF survey first."]
    out = ["# RF survey files", ""]
    for path in rows[:20]:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        out.append(f"{path.name}  {size} bytes")
    return out


def _help_lines() -> list[str]:
    return [
        "# RF survey",
        "Records signal strength with the current GPS",
        "fix from gpsd or the Recon phone-GPS page.",
        "",
        "Sources:",
        "  Wi-Fi  BSSID, SSID, channel, security",
        "  BLE    address, name, RSSI",
        "  LoRa   source callsign + RSSI when the",
        "         LoRa module is running",
        "",
        "The heatmap is offline and uses no map tiles:",
        "it scales the recorded points into a grid.",
        "",
        "Export writes CSV and GeoJSON next to the",
        "JSONL session file under:",
        "  /var/lib/cinder/rfsurvey",
        "",
        "Starting a survey is confirmed because it",
        "performs Wi-Fi and BLE scans. Nothing uploads.",
    ]
