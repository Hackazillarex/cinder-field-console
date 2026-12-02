"""USB bus, serial port and block-device inventory (read-only)."""

from __future__ import annotations

from ..hardware import usb
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen
from .run import run_output


class USBScreen(ListScreen):
    title = "USB / Serial"
    breadcrumb = "USB"
    subtitle = "Bus, serial-port and block-device inventory. Read-only."

    def on_enter(self) -> None:
        cap = self.app.caps["usb"]
        ports = usb.serial_ports()
        items = [
            MenuItem("USB devices", "lsusb", status="available" if cap.ok else "unavailable",
                     enabled=cap.ok, reason=cap.detail, icon="usb"),
            MenuItem("Serial ports", f"{len(ports)} found", status="available", icon="usb"),
            MenuItem("Block devices", "lsblk", status="available", icon="gpio"),
            MenuItem("Full inventory", "all of the above", status="available", icon="logs"),
            MenuItem("Capability", cap.status, status=cap.status, icon="settings"),
        ]
        self.set_items(items, keep=True)

    def refresh(self) -> None:
        self.on_enter()
        self.app.invalidate()

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "USB devices":
            run_output(self.app, "USB devices",
                       lambda job: _lines(job, usb.devices()), "USB / Devices", timeout=10)
        elif item.label == "Serial ports":
            ports = usb.serial_ports()
            lines = ["# serial ports"] + (ports or ["none", "",
                                                    "Attach a USB-serial adapter and refresh."])
            self.app.push(TextScreen(self.app, "Serial ports", lines, "USB / Serial"))
        elif item.label == "Block devices":
            run_output(self.app, "Block devices",
                       lambda job: _lines(job, usb.block_devices()), "USB / Block", timeout=12)
        elif item.label == "Full inventory":
            run_output(self.app, "USB inventory",
                       lambda job: _lines(job, usb.lines()), "USB / Inventory", timeout=14)
        elif item.label == "Capability":
            self.app.push(TextScreen(self.app, "USB capability", [
                self.app.caps["usb"].as_text(),
                "",
                "# scope",
                "CINDER lists USB and serial hardware but",
                "does not open, mount, flash or write to any",
                "attached device in this release.",
            ], "USB / Capability"))


def _lines(job, lines) -> int:
    for line in lines:
        job.log(line)
    job.progress(1.0, "done")
    return 0
