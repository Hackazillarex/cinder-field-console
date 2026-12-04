"""Live spectrum waterfall: Wi-Fi channels or an optional RTL-SDR sweep."""

from __future__ import annotations

from PIL import Image

from .. import theme
from ..hardware import spectrum
from ..ui.canvas import Canvas
from ..ui.widgets import draw_bottom_bar, draw_top_bar
from .base import Screen, TextScreen
from .run import run_output


#: Dark -> blue -> teal -> amber -> red, matching the Cinder palette.
_STOPS = (
    (0.00, (7, 9, 14)),
    (0.18, (12, 30, 52)),
    (0.40, (16, 92, 112)),
    (0.60, (30, 196, 170)),
    (0.78, (232, 178, 84)),
    (1.00, (240, 78, 66)),
)


def _ramp(value: float) -> tuple[int, int, int]:
    value = max(0.0, min(1.0, value))
    for index in range(1, len(_STOPS)):
        left, lrgb = _STOPS[index - 1]
        right, rrgb = _STOPS[index]
        if value <= right:
            span = right - left
            amount = (value - left) / span if span else 0.0
            return tuple(int(a + (b - a) * amount)
                         for a, b in zip(lrgb, rrgb))
    return _STOPS[-1][1]


#: One pre-computed RGB triple per level keeps a 320-pixel row cheap.
_LUT = [bytes(_ramp(index / 255.0)) for index in range(256)]
_BG = bytes(theme.BG)


def waterfall_image(rows, width: int, height: int) -> Image.Image:
    """Render history rows into an RGB image, newest at the bottom."""
    width = max(1, int(width))
    height = max(1, int(height))
    selected = list(rows)[-height:]
    body = bytearray()
    for row in selected:
        bins = row.bins or (0.0,)
        if len(bins) == 1:
            bins = (bins[0], bins[0])
        count = len(bins)
        for x in range(width):
            position = (x / (width - 1)) * (count - 1) if width > 1 else 0.0
            low = int(position)
            high = min(low + 1, count - 1)
            amount = position - low
            value = bins[low] * (1.0 - amount) + bins[high] * amount
            body += _LUT[int(value * 255)]
    padding = height - len(selected)
    data = _BG * width * max(0, padding) + bytes(body)
    return Image.frombytes("RGB", (width, height), data)


class SpectrumScreen(Screen):
    title = "Wi-Fi Spectrum"
    breadcrumb = "Field / Wi-Fi"

    def __init__(self, app):
        super().__init__(app)
        session = getattr(app, "spectrum_session", None)
        if session is None:
            session = spectrum.SpectrumSession(app.paths, sim=app.sim)
            app.spectrum_session = session
        self.session = session
        self._last_tick = 0.0
        self._sync_subtitle()

    def _sync_subtitle(self) -> None:
        source = "WI-FI" if self.session.source == "wifi" else "RTL-SDR"
        if self.session.frozen:
            state = "frozen"
        elif self.session.running():
            state = "live"
        elif self.session.rows:
            state = "cached"
        else:
            state = "stopped"
        self.subtitle = f"{source} {self.session.band} · {state}"

    def hints(self):
        return [("s", "Start live"), ("m", "Source"), ("b", "Band"),
                ("f", "Freeze"), ("esc", "Back")]

    def on_enter(self) -> None:
        if self.session.source == "wifi" and not self.session.running():
            self.session.preview()
        self._sync_subtitle()

    def on_exit(self) -> None:
        self.session.stop()

    def _start(self) -> None:
        if self.session.source == "wifi":
            self.app.require_active(
                "",
                "Start a Wi-Fi channel spectrum. It performs local Wi-Fi scans "
                "(probe requests) and writes nothing until you export.",
                self._do_start)
        else:
            self._do_start()

    def _do_start(self) -> None:
        ok, why = self.session.start()
        self.app.toast(why[:72] if not ok else f"spectrum: {why}")
        self._sync_subtitle()
        self.app.invalidate()

    def on_key(self, event) -> bool:
        key = event.key
        if key == "esc":
            self.app.back()
            return True
        if key == "?" or key == "help":
            self.app.push(TextScreen(self.app, "Spectrum", _help_lines(), "Spectrum / Help"))
            return True
        if key == "s":
            if self.session.running():
                self.session.stop()
                self.app.toast("spectrum stopped")
            else:
                self._start()
            self._sync_subtitle()
            self.app.invalidate()
            return True
        if key == "m":
            before = self.session.source
            after = self.session.cycle_source()
            if after == before:
                ok, why = self.session.sdr.available()
                self.app.toast(f"SDR unavailable: {why}" if not ok else "no other source")
            else:
                self.app.toast(f"source: {after}")
            if after == "wifi" and not self.session.running():
                self.session.preview()
            self._sync_subtitle()
            self.app.invalidate()
            return True
        if key == "b":
            band = self.session.cycle_band()
            if self.session.source == "wifi" and not self.session.running():
                self.session.preview()
            self.app.toast(f"band: {band}")
            self._sync_subtitle()
            self.app.invalidate()
            return True
        if key == "f":
            self.session.frozen = not self.session.frozen
            self.app.toast("frozen" if self.session.frozen else "live")
            self._sync_subtitle()
            self.app.invalidate()
            return True
        if key == "e":
            if not self.session.rows:
                self.app.toast("nothing to export yet")
                return True
            run_output(self.app, "Spectrum export",
                       lambda job: self.session.export(job),
                       "Spectrum / Export", timeout=30)
            return True
        return False

    def on_tick(self, now: float) -> bool:
        if now - self._last_tick < 0.55:
            return False
        self._last_tick = now
        if not self.session.running() or self.session.frozen:
            return False
        self.session.sample()
        self._sync_subtitle()
        self.app.invalidate()
        return True

    def draw(self, c: Canvas) -> None:
        draw_top_bar(c, self.app, self)
        self._sync_subtitle()
        self.draw_header(c)
        x0, y0, x1, y1 = self.body_rect()
        stats = self.session.status()

        image_h = max(20, (y1 - y0) - 30)
        latest = self.session.latest()
        cached_only = (latest is not None and not stats["running"]
                       and latest.meta.get("cached")
                       and len(self.session.rows) <= 2)
        if cached_only:
            self._draw_cached(c, latest, x0, y0, x1, image_h)
            if latest.meta.get("aps", 0) == 0:
                c.text(((x0 + x1) // 2, y0 + image_h // 2),
                       "no cached APs · S to scan live", theme.SMALL_FONT,
                       theme.TEXT_FAINT, anchor="mm")
        else:
            image = waterfall_image(self.session.rows, x1 - x0 + 1, image_h)
            c.image.paste(image, (x0, y0))
        c.rect((x0 - 1, y0 - 1, x1 + 1, y0 + image_h), outline=theme.LINE)

        if latest is None:
            c.text(((x0 + x1) // 2, y0 + image_h // 2),
                   "waiting for a scan" if stats["running"] else "press S to start",
                   theme.BODY_FONT, theme.TEXT_FAINT, anchor="mm")
        else:
            bins = latest.bins or (0.0,)
            if len(bins) > 1:
                peak_x = x0 + int((latest.peak_index / (len(bins) - 1)) *
                                  max(1, x1 - x0))
                c.rect((peak_x - 1, y0, peak_x + 1, y0 + 3), fill=theme.AMBER)
            tick_y = y0 + image_h + 2
            for fraction, label in latest.ticks:
                tx = x0 + int(fraction * max(1, x1 - x0))
                c.text((tx, tick_y), label, theme.SMALL_FONT,
                       theme.TEXT_FAINT, anchor="ma" if fraction > 0.05 else "la")

        stat_y = y1 - 8
        if latest is not None:
            left = f"peak {latest.peak_label}  {latest.peak_dbm:.0f} dBm"
            c.text((x0, stat_y), left, theme.SMALL_FONT, theme.AMBER, anchor="lm")
            if latest.meta.get("kind") == "wifi":
                right = (f"{latest.meta.get('aps', 0)} APs · quiet ch "
                         f"{latest.meta.get('quiet_channel', '-')}")
            else:
                right = f"{len(latest.values)} bins · {latest.band}"
            c.text((x1, stat_y), right, theme.SMALL_FONT,
                   theme.TEXT_DIM, anchor="rm")
        if stats["frozen"]:
            c.text((x1, y0 + 2), "FROZEN", theme.SMALL_FONT, theme.AMBER,
                   bold=True, anchor="ra")
        elif stats["running"]:
            c.text((x1, y0 + 2), "LIVE", theme.SMALL_FONT, theme.ACID,
                   bold=True, anchor="ra")
        elif self.session.rows:
            c.text((x1, y0 + 2), "CACHED", theme.SMALL_FONT, theme.TEXT_DIM,
                   bold=True, anchor="ra")
        if stats["error"]:
            c.text((x0, y0 + 12), c.fit(stats["error"], x1 - x0 - 8,
                                       theme.SMALL_FONT),
                   theme.SMALL_FONT, theme.RED)
        self.right_hint = f"{stats['source']} {stats['band']}"
        draw_bottom_bar(c, self)


    def _draw_cached(self, c: Canvas, row: spectrum.SpectrumRow,
                     x0: int, y0: int, x1: int, height: int) -> None:
        """A cached scan is a snapshot, so draw bars instead of fake history."""
        c.rect((x0, y0, x1, y0 + height), fill=theme.PANEL)
        bins = row.bins or (0.0,)
        count = len(bins)
        width = x1 - x0 + 1
        gap = 2 if count <= 16 else 0
        bar_w = max(1, (width - (count - 1) * gap) // max(1, count))
        base = y0 + height - 1
        for index, value in enumerate(bins):
            bx = x0 + index * (bar_w + gap)
            bar_h = max(1, int(value * (height - 2)))
            c.rect((bx, base - bar_h, bx + bar_w - 1, base),
                   fill=_ramp(value))
        c.line((x0, base, x1, base), fill=theme.LINE)


def _help_lines() -> list[str]:
    return [
        "# Spectrum",
        "A waterfall of nearby radio activity.",
        "",
        "# Wi-Fi source",
        "Each column is a 2.4/5 GHz channel. The",
        "colour is the strongest AP on that channel;",
        "the counter is how many APs are visible.",
        "",
        "Opening the screen loads a cached scan, so",
        "you see Wi-Fi immediately. S starts a live",
        "scan (active, confirmed). Nothing uploads.",
        "",
        "# RTL-SDR source",
        "If rtl_power is installed and a compatible",
        "dongle is attached, M switches to a real",
        "frequency sweep. Presets: FM, AIR, 433,",
        "868, 915 and 2.4G. Receive-only.",
        "",
        "# Keys",
        "S start/stop   M source   B band",
        "F freeze       E export CSV",
        "Esc back",
        "",
        "Exports go to /var/lib/cinder/spectrum.",
        "The built-in radio cannot show a true FFT;",
        "the Wi-Fi view is channel occupancy.",
    ]
