"""Radio adapter picker and lease status."""

from __future__ import annotations

from ..hardware import radio
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen


class RadioScreen(ListScreen):
    title = "Radio adapters"
    breadcrumb = "Wi-Fi / Radio"
    subtitle = "Choose the USB monitor adapter; the default-route link is refused."

    def __init__(self, app):
        super().__init__(app)
        self._build()

    def _build(self) -> None:
        data = self.app.paths.data
        preferred = radio.load_preferred(data)
        rows = radio.interface_rows()
        items = [
            MenuItem("Auto select", preferred or "automatic",
                     status="available", icon="settings", data=""),
        ]
        for row in rows:
            flags = []
            if row["default"]:
                flags.append("default")
            if row["usb"]:
                flags.append("USB")
            if row["monitor"]:
                flags.append("monitor")
            if row["ap"]:
                flags.append("AP")
            detail = f"{row['type'] or '?'} {' '.join(flags) or '-'}"
            enabled = bool(row["monitor"])
            reason = "driver does not advertise monitor mode"
            if row["default"]:
                enabled = False
                reason = "this is the default-route interface"
            items.append(MenuItem(
                ("* " if row["name"] == preferred else "") + row["name"],
                detail, status="available" if enabled else "degraded",
                enabled=enabled, reason=reason, icon="wifi",
                data=row["name"]))
        items += [
            MenuItem("Status", "leases + drivers", status="available",
                     icon="shield"),
            MenuItem("Panic stop", "release radio + restore adapters",
                     status="available", icon="power", meta={"active": True}),
        ]
        self.set_items(items, keep=False)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "Status":
            self.app.push(TextScreen(self.app, "Radio status",
                                     radio.status_lines(self.app.paths.data),
                                     "Wi-Fi / Radio / Status"))
            return
        if item.label == "Panic stop":
            self.app.require_active(
                "", "Stop every active radio job and restore monitor/AP "
                    "interfaces to managed mode.",
                self.app.panic_stop, confirm_key="STOP", confirm_label="Stop all")
            return
        if item.data is None:
            return
        name = str(item.data)
        radio.save_preferred(self.app.paths.data, name)
        self.app.toast(f"monitor adapter {name or 'auto'}")
        self._build()
