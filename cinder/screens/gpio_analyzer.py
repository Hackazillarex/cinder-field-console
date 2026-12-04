"""Slow, read-only GPIO logic monitor with a live trace."""

from __future__ import annotations

from .. import theme
from ..hardware import gpio_analyzer
from ..ui.canvas import Canvas
from ..ui.widgets import draw_bottom_bar, draw_top_bar
from .base import Screen, TextScreen


class LogicMonitorScreen(Screen):
    title = "Logic monitor"
    breadcrumb = "GPIO / Logic"

    def __init__(self, app, chip: str = gpio_analyzer.DEFAULT_CHIP,
                 line: int = gpio_analyzer.DEFAULT_LINE):
        super().__init__(app)
        self.monitor = gpio_analyzer.PinMonitor(
            chip=chip, line=line, sim=app.sim)
        self.subtitle = f"{chip} line {line} · read-only"

    def hints(self):
        return [("s", "Start/Stop"), ("r", "Reset"), ("esc", "Back")]

    def on_enter(self) -> None:
        ok, why = self.monitor.start()
        if not ok:
            self.app.toast(why[:70])
        self.right_hint = "READ ONLY"

    def on_exit(self) -> None:
        self.monitor.stop()

    def on_key(self, event) -> bool:
        if event.key == "esc":
            self.app.back()
            return True
        if event.key == "s":
            if self.monitor.running():
                self.monitor.stop()
                self.app.toast("monitor stopped")
            else:
                ok, why = self.monitor.start()
                self.app.toast(why[:70] if not ok else "monitor started")
            return True
        if event.key == "r":
            self.monitor.reset()
            self.app.toast("trace reset")
            return True
        if event.key == "?" or event.key == "help":
            self.app.push(TextScreen(self.app, "Logic monitor",
                                     _help_lines(), "GPIO / Logic / Help"))
            return True
        return False

    def on_tick(self, now: float) -> bool:
        if not self.monitor.samples:
            return False
        if int(now * 12) == int(getattr(self, "_last_tick", 0) * 12):
            return False
        self._last_tick = now
        self.app.invalidate()
        return True

    def draw(self, c: Canvas) -> None:
        draw_top_bar(c, self.app, self)
        self.draw_header(c)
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
            # Draw as a step waveform so the level is visible between edges.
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
        if status.error:
            c.text((x0, y0 + height + 28),
                   c.fit(status.error, x1 - x0, theme.SMALL_FONT),
                   theme.SMALL_FONT, theme.RED)
        else:
            c.text((x0, y0 + height + 28),
                   "slow poll: buttons, relays, bus-idle",
                   theme.SMALL_FONT, theme.TEXT_FAINT)
        draw_bottom_bar(c, self)


def _help_lines() -> list[str]:
    return [
        "# Logic monitor",
        "Reads one GPIO line in a loop and draws",
        "the level over time. It never writes a pin.",
        "",
        "This is a slow monitor. It polls gpioget",
        "roughly 30 times a second, so it is useful",
        "for buttons, relays, sensors and checking",
        "whether a bus is idle. It is not a UART",
        "decoder and will miss fast edges.",
        "",
        "# Keys",
        "S start/stop   R reset   Esc back",
        "",
        "# Safety",
        "Read-only by design. The CardputerZero",
        "GPIO lines overlap the display, keyboard,",
        "audio codec and power rails, so this build",
        "does not expose gpioset.",
    ]
