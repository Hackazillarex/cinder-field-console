"""RF Ops: BLE trackers, RF survey and the authorized Wi-Fi attack lab."""

from __future__ import annotations

from ..hardware import attacklab, tracker
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen


class RFOpsScreen(ListScreen):
    title = "RF Ops"
    breadcrumb = "RF Ops"
    subtitle = "BLE trackers, GPS signal survey and authorized Wi-Fi testing."

    def on_enter(self) -> None:
        self._build()

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def _build(self) -> None:
        monitor = getattr(self.app, "tracker_monitor", None)
        tracker_status = monitor.status() if monitor is not None else {
            "trackers": 0, "following": 0, "running": False}
        survey = getattr(self.app, "rfsurvey_session", None)
        survey_status = survey.status() if survey is not None else {
            "samples": 0, "running": False}
        attack = attacklab.available()
        items = [
            MenuItem("BLE Trackers",
                     f"{tracker_status['trackers']} seen · "
                     f"{tracker_status['following']} following",
                     status="available" if tracker.available()[0] else "degraded",
                     icon="ir", meta={"active": True}),
            MenuItem("RF Survey",
                     f"{survey_status['samples']} samples"
                     + (" · running" if survey_status["running"] else ""),
                     status="available", icon="net", meta={"active": True}),
            MenuItem("Wi-Fi Attack Lab",
                     f"{sum(attack.values())}/{len(attack)} modules",
                     status="available" if attack["monitor"] else "degraded",
                     icon="wifi", meta={"active": True}),
            MenuItem("Status", "tools + adapter",
                     status="available", icon="shield"),
            MenuItem("How RF Ops works", "read this first",
                     status="available", icon="help"),
        ]
        self.set_items(items, keep=False)

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "BLE Trackers":
            from .tracker import TrackerScreen
            self.app.push(TrackerScreen(self.app))
        elif item.label == "RF Survey":
            from .rfsurvey import RfSurveyScreen
            self.app.push(RfSurveyScreen(self.app))
        elif item.label == "Wi-Fi Attack Lab":
            from .attacklab import AttackLabScreen
            self.app.push(AttackLabScreen(self.app))
        elif item.label == "Status":
            self.app.push(TextScreen(self.app, "RF Ops status",
                                     _status_lines(self.app),
                                     "RF Ops / Status"))
        elif item.label == "How RF Ops works":
            self.app.push(TextScreen(self.app, "RF Ops", _help_lines(),
                                     "RF Ops / Help"))


def _status_lines(app) -> list[str]:
    monitor = getattr(app, "tracker_monitor", None)
    survey = getattr(app, "rfsurvey_session", None)
    lines = ["# RF Ops", "", "# BLE trackers"]
    lines += (monitor.lines() if monitor is not None else tracker.lines())
    lines += ["", "# RF survey"]
    lines += (survey.lines() if survey is not None else
              ["no survey session yet"])
    lines += ["", "# attack lab"]
    lines += attacklab.lines(app.paths)
    return lines


def _help_lines() -> list[str]:
    return [
        "# RF Ops",
        "Three field tools share this screen.",
        "",
        "BLE Trackers",
        "  Finds common tracker advertisements and",
        "  watches for devices that keep following you.",
        "",
        "RF Survey",
        "  Records Wi-Fi, BLE and LoRa RSSI with GPS,",
        "  draws an offline heatmap and exports",
        "  CSV/GeoJSON under /var/lib/cinder/rfsurvey.",
        "",
        "Wi-Fi Attack Lab",
        "  Authorized testing only. Targeted deauth,",
        "  PMKID/handshake capture, rogue AP, beacon",
        "  flood and WPS tools. Every action is",
        "  target-specific and confirmed.",
        "",
        "The LoRa survey source only has data when the",
        "Cap LoRa-1262 is detected and the radio is running.",
    ]
