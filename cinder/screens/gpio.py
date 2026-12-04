"""GPIO and I2C inspection.

Read-only by design.  Writing pins on a board where they also drive the
display, keyboard and codec is too easy to get wrong without a per-board map,
so no write path is exposed in this release.
"""

from __future__ import annotations

from ..hardware import gpio, gpio_analyzer
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen
from .run import run_output


class GPIOScreen(ListScreen):
    title = "GPIO"
    breadcrumb = "GPIO"
    subtitle = "Line map and I2C inventory. Writes are deliberately disabled."

    def on_enter(self) -> None:
        cap = self.app.caps["gpio"]
        chips = gpio.chips()
        items = [
            MenuItem("GPIO chips", f"{len(chips)} reported",
                     status="available" if cap.ok else "unavailable",
                     enabled=cap.ok, reason=cap.detail, icon="gpio"),
            MenuItem("Line map", "gpioinfo", status="available" if cap.ok else "unavailable",
                     enabled=cap.ok, reason=cap.detail, icon="logs"),
            MenuItem("Read a line", "gpioget", status="available" if cap.ok else "unavailable",
                     enabled=cap.ok, reason=cap.detail, icon="shield"),
            MenuItem("Logic monitor", "slow live trace, read-only",
                     status="available" if cap.ok else "unavailable",
                     enabled=cap.ok, reason=cap.detail, icon="gpio"),
            MenuItem("I2C scan bus 1", "i2cdetect", status="unverified", icon="gpio"),
            MenuItem("I2C devices", "named addresses", status="unverified",
                     icon="logs"),
            MenuItem("Why writes are off", "policy", status="available", icon="help"),
            MenuItem("Capability", cap.status, status=cap.status, icon="settings"),
        ]
        self.set_items(items, keep=True)

    def refresh(self) -> None:
        self.on_enter()
        self.app.invalidate()

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "GPIO chips":
            run_output(self.app, "GPIO chips",
                       lambda job: _lines(job, gpio.chips()), "GPIO / Chips", timeout=10)
        elif item.label == "Line map":
            run_output(self.app, "GPIO line map",
                       lambda job: _lines(job, gpio.line_info()), "GPIO / Lines", timeout=14)
        elif item.label == "Read a line":
            self.app.prompt("Read GPIO", "chip and line, e.g. gpiochip0 17", "", self._read)
        elif item.label == "Logic monitor":
            self.app.prompt(
                "Logic monitor", "chip and line, e.g. gpiochip0 17",
                f"{gpio_analyzer.DEFAULT_CHIP} {gpio_analyzer.DEFAULT_LINE}",
                self._monitor)
        elif item.label == "I2C scan bus 1":
            run_output(self.app, "I2C scan",
                       lambda job: _lines(job, gpio.i2c_scan(1)), "GPIO / I2C", timeout=14)
        elif item.label == "I2C devices":
            run_output(self.app, "I2C devices",
                       lambda job: _i2c_devices(job), "GPIO / I2C", timeout=14)
        elif item.label == "Why writes are off":
            self.app.push(TextScreen(self.app, "GPIO writes", [
                "# read-only by design",
                "The CardputerZero GPIO lines overlap the",
                "display, keyboard, audio codec and power",
                "rails.  A wrong write can blank the panel",
                "or brown out the board.",
                "",
                "A future release may add a reviewed board",
                "map with per-line capabilities.  This build",
                "does not expose gpioset.",
            ], "GPIO / Policy"))
        elif item.label == "Capability":
            self.app.push(TextScreen(self.app, "GPIO capability", [
                self.app.caps["gpio"].as_text(),
                "",
                "# tools",
            ] + ([t for t in ("gpiodetect", "gpioinfo", "gpioget", "gpioset", "i2cdetect")
                  if __import__("shutil").which(t)] or ["none"]), "GPIO / Capability"))

    def _read(self, text: str) -> None:
        parts = text.split()
        if len(parts) != 2:
            self.app.toast("Use: gpiochip0 17")
            return
        chip, raw_line = parts
        try:
            line = int(raw_line)
        except ValueError:
            self.app.toast("Line must be a number")
            return
        ok, value = gpio.read_line(chip, line)
        self.app.push(TextScreen(self.app, "GPIO read", [
            f"chip   {chip}",
            f"line   {line}",
            f"value  {value if ok else 'error'}",
            "",
            "# note",
            "gpioget only reads the current level.",
            "It does not change pin direction or state.",
        ], "GPIO / Read"))

    def _monitor(self, text: str) -> None:
        parts = text.split()
        if len(parts) != 2:
            self.app.toast("Use: gpiochip0 17")
            return
        chip, raw_line = parts
        try:
            line = int(raw_line)
        except ValueError:
            self.app.toast("Line must be a number")
            return
        from .gpio_analyzer import LogicMonitorScreen
        self.app.push(LogicMonitorScreen(self.app, chip, line))


def _i2c_devices(job) -> int:
    rows, error = gpio_analyzer.i2c_scan(1)
    job.log("# I2C bus 1")
    if error:
        job.log("!" + error)
        job.progress(100, "failed")
        return 1
    if not rows:
        job.log("no devices responded")
    for address, label in rows:
        job.log(f"0x{address:02x}  {label}")
    job.progress(100, "done")
    return 0


def _lines(job, lines) -> int:
    for line in lines:
        job.log(line)
    job.progress(1.0, "done")
    return 0
