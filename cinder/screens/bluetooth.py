"""Bluetooth inventory and explicit discovery."""

from __future__ import annotations

from ..hardware import bluetooth
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen
from .run import run_output


class BluetoothScreen(ListScreen):
    title = "Bluetooth"
    breadcrumb = "Bluetooth"
    subtitle = "Adapter and paired-device inventory. Discovery is active."

    def on_enter(self) -> None:
        self._build()

    def _build(self) -> None:
        cap = self.app.caps["bluetooth"]
        try:
            paired = len(bluetooth.paired_devices())
        except Exception:
            paired = 0
        items = [
            MenuItem("Adapter info", "bluetoothctl show", status="available", icon="bt"),
            MenuItem("Paired devices", f"{paired} known", status="available", icon="usb"),
            MenuItem("Active discovery", "8s, ACTIVE", status="available", icon="ir",
                     meta={"active": True}),
            MenuItem("Adapter capability", cap.status, status=cap.status, icon="settings"),
        ]
        if not cap.ok:
            for item in items[:3]:
                item.enabled = False
                item.reason = cap.detail or "bluetoothctl unavailable"
        self.set_items(items, keep=False)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "Adapter info":
            run_output(self.app, "Adapter info",
                       lambda job: _lines(job, bluetooth.adapter_info()), "Bluetooth")
        elif item.label == "Paired devices":
            rows = bluetooth.paired_devices()
            if self.app.sim and not rows:
                rows = [bluetooth.BTDevice("02:11:22:33:44:55", "SIM keyboard"),
                        bluetooth.BTDevice("02:aa:bb:cc:dd:ee", "SIM headset")]
            self.app.push(DeviceListScreen(self.app, rows))
        elif item.label == "Active discovery":
            self.app.require_active("", "Start Bluetooth discovery for 8 seconds.", self._scan)
        elif item.label == "Adapter capability":
            self.app.push(TextScreen(self.app, "BT capability",
                                     [self.app.caps["bluetooth"].as_text(), ""] +
                                     bluetooth.settings_lines(), "Bluetooth / Capability"))

    def _scan(self) -> None:
        def work(job):
            job.log("# active discovery (confirmed by operator)")
            rows = bluetooth.scan(8, job)
            for row in rows:
                job.log(f"{row.address}  {row.display}")
            job.log(f"# {len(rows)} devices")
            job.progress(1.0, "done")
            return rows

        run_output(self.app, "Active discovery", work, "Bluetooth", timeout=20)


def _lines(job, lines):
    for line in lines:
        job.log(line)
    job.progress(1.0, "done")
    return 0


class DeviceListScreen(ListScreen):
    title = "Devices"
    breadcrumb = "Bluetooth / Devices"
    empty_text = "No paired devices."

    def __init__(self, app, rows):
        super().__init__(app)
        self.rows = rows
        self.set_items([MenuItem(r.display, r.address, status="available", data=r) for r in rows],
                       keep=False)

    def on_activate(self, item: MenuItem) -> None:
        row = item.data
        self.app.push(TextScreen(self.app, "Device", [
            f"name     {row.display}",
            f"address  {row.address}",
            "",
            "CINDER does not pair, connect or send",
            "files to Bluetooth devices in this build.",
        ], "Bluetooth / Device"))

    def hints(self):
        return [("up/down", "Move"), ("enter", "Details"), ("esc", "Back")]
