"""Pin picker and slow, read-only GPIO logic monitor."""

from __future__ import annotations

from .. import theme
from ..hardware import gpio_analyzer
from ..ui.canvas import Canvas
from ..ui.widgets import MenuItem, draw_bottom_bar, draw_top_bar
from .base import ListScreen, Screen, TextScreen


def _discover():
    return gpio_analyzer.list_pins()


class PinPickerScreen(ListScreen):
    """List the pins Cinder can actually read, without asking for a chip name."""

    title = "Logic monitor"
    breadcrumb = "Tools / Logic"
    subtitle = "Pick a discovered pin, or watch the demo. No typing."
    empty_text = "No unused input pins found."
    key_hints = [("up/down", "Move"), ("enter", "Open"),
                 ("r", "Refresh"), ("esc", "Back")]

    def on_enter(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.set_items([_demo_item()], keep=True)
        self.start("Discover GPIO pins", _discover, timeout=14)

    def on_loaded(self, result) -> None:
        pins, error = result if isinstance(result, tuple) else (result, "")
        items = [_demo_item()]
        for pin in pins or []:
            items.append(MenuItem(
                pin.display,
                pin.detail,
                status="available" if pin.readable else "degraded",
                icon="gpio",
                enabled=pin.readable,
                reason="in use" if not pin.readable else "",
                meta={"pin": pin},
            ))
        if error:
            items.append(MenuItem(
                "GPIO discovery failed", error[:70], status="error",
                icon="shield", enabled=False, reason=error))
        elif not pins:
            items.append(MenuItem(
                "No unused input pins", "try Demo; free a line and refresh",
                status="degraded", icon="gpio", enabled=False,
                reason="no readable input lines were found"))
        self.set_items(items, keep=True)

    def on_activate(self, item: MenuItem) -> None:
        if item.meta.get("demo"):
            self.app.push(LogicMonitorScreen(self.app, demo=True))
            return
        pin = item.meta.get("pin")
        if pin is not None:
            self.app.push(LogicMonitorScreen(self.app, pin=pin))


def _demo_item() -> MenuItem:
    return MenuItem("Demo trace", "no hardware",
                    status="available", icon="gpio", meta={"demo": True})


class LogicMonitorScreen(Screen):
    title = "Logic monitor"
    breadcrumb = "GPIO / Logic"

    def __init__(self, app, pin: gpio_analyzer.PinInfo | None = None,
                 demo: bool = False):
        super().__init__(app)
        self.auto = pin is None and not demo
        self.demo = demo
        self.pin = pin
        self.monitor: gpio_analyzer.PinMonitor | None = None
        self.start_error = ""
        self.auto_error = ""
        self._auto_job = None
        if demo:
            self._make_demo("no hardware needed")
        elif pin is not None:
            self._make_live(pin)
        else:
            self.subtitle = "AUTO · detecting the most active pin…"
            self.right_hint = "AUTO"

    def _make_live(self, pin: gpio_analyzer.PinInfo, auto: bool = False) -> None:
        self.demo = False
        self.auto = False
        self.pin = pin
        self.monitor = gpio_analyzer.PinMonitor(
            chip=pin.chip, line=pin.line, sim=self.app.sim)
        prefix = "AUTO · " if auto else ""
        self.subtitle = f"{prefix}{pin.display} · {pin.chip} line {pin.line}"
        self.right_hint = "AUTO LIVE" if auto else "READ ONLY"

    def _make_demo(self, reason: str) -> None:
        self.demo = True
        self.auto = False
        self.pin = gpio_analyzer.PinInfo(
            chip="demo", line=0, name="Demo", direction="input")
        self.monitor = gpio_analyzer.PinMonitor(sim=True)
        self.subtitle = f"DEMO · {reason}"
        self.right_hint = "DEMO"

    def _start_auto(self) -> None:
        self.auto = True
        self.demo = False
        self.pin = None
        self.monitor = None
        self.start_error = ""
        self.auto_error = ""
        self.subtitle = "AUTO · detecting the most active pin…"
        self.right_hint = "AUTO"
        self._auto_job = self.app.start_job(
            "Auto pin", lambda job: gpio_analyzer.auto_pin())
        self.app.invalidate()

    def _activate(self) -> None:
        if self.monitor is None:
            return
        ok, why = self.monitor.start()
        self.start_error = "" if ok else why

    def hints(self):
        if self.monitor is None:
            return [("a", "Re-scan"), ("p", "Pick"), ("esc", "Back")]
        if self.demo:
            return [("s", "Start/Stop"), ("a", "Auto"), ("p", "Pick"),
                    ("esc", "Back")]
        return [("s", "Start/Stop"), ("p", "Pick"), ("a", "Auto"),
                ("esc", "Back")]

    def on_enter(self) -> None:
        if self.auto:
            self._start_auto()
            return
        self._activate()
        self.right_hint = "DEMO" if self.demo else "READ ONLY"

    def on_exit(self) -> None:
        if self._auto_job is not None:
            try:
                self._auto_job.cancel()
            except Exception:
                pass
            self._auto_job = None
        if self.monitor is not None:
            self.monitor.stop()

    def _pick(self) -> None:
        if len(self.app.stack) <= 1:
            return
        from .gpio_analyzer import PinPickerScreen
        self.app.pop()
        self.app.push(PinPickerScreen(self.app))

    def on_key(self, event) -> bool:
        if event.key == "esc":
            self.app.back()
            return True
        if event.key == "p":
            self._pick()
            return True
        if event.key == "d" and not self.demo:
            self.app.pop()
            self.app.push(LogicMonitorScreen(self.app, demo=True))
            return True
        if event.key == "a":
            if self.monitor is not None:
                self.monitor.stop()
            self._start_auto()
            return True
        if event.key == "s":
            if self.auto or self.monitor is None:
                self.app.toast("auto-detect is still running")
                return True
            if self.monitor.running():
                self.monitor.stop()
                self.app.toast("monitor stopped")
            else:
                ok, why = self.monitor.start()
                self.start_error = "" if ok else why
                self.app.toast(why[:70] if not ok else "monitor started")
            return True
        if event.key == "r":
            if self.monitor is None:
                self.app.toast("nothing to reset yet")
                return True
            self.monitor.reset()
            self.start_error = ""
            self.app.toast("trace reset")
            return True
        if event.key == "?" or event.key == "help":
            self.app.push(TextScreen(self.app, "Logic monitor",
                                     _help_lines(), "GPIO / Logic / Help"))
            return True
        return False

    def on_tick(self, now: float) -> bool:
        if self._auto_job is not None:
            if not self._auto_job.done:
                return True
            job, self._auto_job = self._auto_job, None
            if job.error:
                self._make_demo(job.error[:40])
            else:
                result = job.result if isinstance(job.result, tuple) else (None, "")
                pin, error = result
                if pin is None:
                    self._make_demo(error or "no activity detected")
                else:
                    self._make_live(pin, auto=True)
            self._activate()
            self.app.invalidate()
            return True
        if self.monitor is None or not self.monitor.samples:
            return False
        if int(now * 12) == int(getattr(self, "_last_tick", 0) * 12):
            return False
        self._last_tick = now
        self.app.invalidate()
        return True

    def draw(self, c: Canvas) -> None:
        draw_top_bar(c, self.app, self)
        self.draw_header(c)
        if self.monitor is None:
            self._draw_auto(c)
            draw_bottom_bar(c, self)
            return
        if self.start_error:
            self._draw_error(c)
            draw_bottom_bar(c, self)
            return
        x0, y0, x1, y1 = self.body_rect()
        width = max(8, x1 - x0 + 1)
        height = max(20, (y1 - y0) - 34)
        top = y0 + 4
        bottom = y0 + height - 4
        mid = (top + bottom) // 2

        c.rect((x0, y0, x1, y0 + height), fill=theme.PANEL)
        for index in range(1, 5):
            gx = x0 + (width * index) // 5
            c.line((gx, y0, gx, y0 + height), fill=theme.LINE_SOFT)
        c.line((x0, mid, x1, mid), fill=theme.LINE_SOFT)

        rows = self.monitor.trace(width, window=6.0)
        if len(rows) > 1:
            points = []
            for index, (_ts, value) in enumerate(rows):
                px = x0 + int(index / (len(rows) - 1) * (width - 1))
                py = top if value else bottom
                points.append((px, py))
            for index in range(1, len(points)):
                x_prev, y_prev = points[index - 1]
                x_now, y_now = points[index]
                c.line((x_prev, y_prev, x_now, y_prev), fill=theme.ACCENT, width=1)
                if y_now != y_prev:
                    c.line((x_now, y_prev, x_now, y_now), fill=theme.ACCENT, width=1)
            c.line((points[-1][0], points[-1][1], x1, points[-1][1]),
                   fill=theme.ACCENT, width=1)
        else:
            c.text(((x0 + x1) // 2, y0 + height // 2),
                   "waiting for gpioget" if not self.monitor.samples else "no trace",
                   theme.SMALL_FONT, theme.TEXT_FAINT, anchor="mm")

        status = self.monitor.status()
        state = "HIGH" if status.value else ("LOW" if status.value == 0 else "-")
        state_colour = theme.ACID if status.value else theme.BLUE
        c.text((x0, y0 + height + 4), f"state {state}", theme.BODY_FONT,
               state_colour, bold=True)
        c.text((x1, y0 + height + 4),
               f"{status.transitions} edges · {status.hz:.2f} Hz",
               theme.SMALL_FONT, theme.TEXT_DIM, anchor="ra")
        c.text((x0, y0 + height + 16),
               f"duty {status.duty * 100:.0f}% · {status.samples} samples · "
               f"{status.elapsed:.1f}s",
               theme.SMALL_FONT, theme.TEXT_FAINT)
        c.text((x0, y0 + height + 28),
               "demo trace" if self.demo else "slow poll: buttons, relays, bus-idle",
               theme.SMALL_FONT, theme.TEXT_FAINT)
        if self.demo:
            c.text((x1, y0 + 2), "DEMO", theme.SMALL_FONT, theme.AMBER,
                   bold=True, anchor="ra")
        draw_bottom_bar(c, self)

    def _draw_auto(self, c: Canvas) -> None:
        x0, y0, x1, y1 = self.body_rect()
        c.rect((x0, y0, x1, y1), fill=theme.PANEL, outline=theme.ACCENT_DIM)
        mid = (x0 + x1) // 2
        c.text((mid, y0 + 26), "Auto-detecting the most active pin",
               theme.BODY_FONT, theme.ACCENT, bold=True, anchor="mm")
        c.text((mid, y0 + 44), "no selection needed", theme.SMALL_FONT,
               theme.TEXT_DIM, anchor="mm")
        c.text((mid, y0 + 64), "watching readable input pins for activity…",
               theme.SMALL_FONT, theme.TEXT_FAINT, anchor="mm")
        c.text((mid, y0 + 82), "A re-scan   P pick   Esc back",
               theme.SMALL_FONT, theme.TEXT_FAINT, anchor="mm")

    def _draw_error(self, c: Canvas) -> None:
        x0, y0, x1, y1 = self.body_rect()
        c.rect((x0, y0, x1, y1), fill=theme.PANEL, outline=theme.RED)
        c.text((x0 + 6, y0 + 6), "Could not read this pin", theme.BODY_FONT,
               theme.RED, bold=True)
        c.text((x1 - 6, y0 + 6), "p pick · d demo", theme.SMALL_FONT,
               theme.ACCENT, bold=True, anchor="ra")
        c.text((x0 + 6, y0 + 22),
               f"{self.pin.chip} line {self.pin.line}", theme.SMALL_FONT,
               theme.TEXT_DIM)
        lines = c.wrap(self.start_error, x1 - x0 - 12, theme.SMALL_FONT)
        for index, line in enumerate(lines[:4]):
            c.text((x0 + 6, y0 + 36 + index * 12), line, theme.SMALL_FONT,
                   theme.TEXT)
        c.text((x0 + 6, y1 - 28), "Common causes:", theme.SMALL_FONT,
               theme.TEXT_FAINT)
        c.text((x0 + 6, y1 - 16),
               "used by a driver · output-only · permission denied",
               theme.SMALL_FONT, theme.TEXT_FAINT)


def _help_lines() -> list[str]:
    return [
        "# Logic monitor",
        "Reads one GPIO line in a loop and draws",
        "the level over time. It never writes a pin.",
        "",
        "Open Tools -> Logic, then pick a pin from",
        "the discovered list. You do not need to",
        "know a chip name or line number.",
        "",
        "Demo trace is synthetic and needs no",
        "hardware; use it to see how the screen",
        "works or to test the UI.",
        "",
        "This is a slow monitor. It polls gpioget",
        "roughly 30 times a second, so it is useful",
        "for buttons, relays, sensors and checking",
        "whether a bus is idle. It is not a UART",
        "decoder and will miss fast edges.",
        "",
        "# Keys",
        "S start/stop   R reset   P pick a pin",
        "D demo         Esc back",
        "",
        "# Safety",
        "Read-only by design. The CardputerZero",
        "GPIO lines overlap the display, keyboard,",
        "audio codec and power rails, so this build",
        "does not expose gpioset.",
    ]
