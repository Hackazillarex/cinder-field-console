"""Pager-style passive reconnaissance: APs, clients and probe requests."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from .. import theme
from ..hardware import recon, wifi
from ..ui.canvas import Canvas
from ..ui.widgets import MenuItem
from .base import ListScreen, Screen, TextScreen

BAND_SETS = [
    ({"2.4", "5"}, "2.4 + 5 GHz"),
    ({"2.4"}, "2.4 GHz"),
    ({"2.4", "5", "5dfs"}, "2.4 + 5 + DFS"),
]


def _scanner(app):
    return getattr(app, "recon_scanner", None)


def _snapshot(app) -> dict | None:
    scanner = _scanner(app)
    if scanner is None:
        return None
    return scanner.snapshot()


def _stamp(epoch: float) -> str:
    try:
        return dt.datetime.fromtimestamp(epoch).strftime("%H:%M:%S")
    except (OSError, ValueError):
        return "?"


class ReconScreen(ListScreen):
    title = "Recon"
    breadcrumb = "Recon"
    subtitle = "Passive AP/client/probe mapping. Monitor adapter preferred."

    def __init__(self, app):
        super().__init__(app)
        self.band_index = 0
        self._last_refresh = 0.0
        if app.sim and _scanner(app) is None:
            app.recon_scanner = recon.sim_scanner()

    def on_enter(self) -> None:
        self._build()

    def _build(self) -> None:
        snap = _snapshot(self.app)
        scanner = _scanner(self.app)
        running = bool(scanner and scanner.running)
        mode = "monitor" if snap and snap["mode"] == "monitor" else (
            "cached" if snap else "idle")
        if self.app.sim:
            mode = "simulator"
        aps = len(snap["aps"]) if snap else 0
        clients = len(snap["clients"]) if snap else 0
        ssids = len(snap["ssids"]) if snap else 0
        pps = snap["pps"] if snap else 0
        mon_ok, mon_note = (True, "simulator") if self.app.sim else recon.monitor_status()
        items = [
            MenuItem("Stop recon" if running else "Start live recon",
                     f"{mode} / {pps} pps" if running else mon_note,
                     status="available" if running or mon_ok else "unverified",
                     icon="wifi", meta={"active": True}),
            MenuItem("Cached AP snapshot", "cached scan",
                     status="available", icon="logs"),
            MenuItem("Access points", f"{aps} seen", status="available", icon="wifi"),
            MenuItem("Clients", f"{clients} tracked", status="available", icon="usb"),
            MenuItem("Probed SSIDs", f"{ssids} networks", status="available", icon="net"),
            MenuItem("Traffic graph", "packets / second", status="available", icon="ir"),
            MenuItem("Export snapshot", "JSON", status="available", icon="logs"),
            MenuItem("Bands", BAND_SETS[self.band_index][1], status="available",
                     icon="settings"),
            MenuItem("Adapter / status", "monitor + driver", status="available",
                     icon="shield"),
        ]
        for item in items[2:5]:
            if not snap:
                item.status = "unavailable"
                item.reason = "start recon or load cached APs"
        self.set_items(items, keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_tick(self, now: float) -> bool:
        if super().on_tick(now):
            return True
        scanner = _scanner(self.app)
        if scanner is not None and scanner.running and now - self._last_refresh >= 1.5:
            self._last_refresh = now
            self.refresh()
            return True
        return False

    def on_activate(self, item: MenuItem) -> None:
        if item.label in ("Start live recon", "Stop recon"):
            if item.label == "Stop recon":
                self._stop()
            else:
                self.app.require_active(
                    "", "Start passive Wi-Fi recon. It uses a monitor-capable "
                        "adapter, hops channels and records nearby frames. It does "
                        "not send probes, deauth or any other frame.",
                    self._start)
        elif item.label == "Cached AP snapshot":
            self._cached()
        elif item.label == "Access points":
            self.app.push(ReconAPScreen(self.app))
        elif item.label == "Clients":
            self.app.push(ReconClientScreen(self.app))
        elif item.label == "Probed SSIDs":
            self.app.push(ReconSSIDScreen(self.app))
        elif item.label == "Traffic graph":
            self.app.push(ReconGraphScreen(self.app))
        elif item.label == "Export snapshot":
            self._export()
        elif item.label == "Bands":
            scanner = _scanner(self.app)
            if scanner is not None and scanner.running:
                self.app.toast("stop recon before changing bands")
                return
            self.band_index = (self.band_index + 1) % len(BAND_SETS)
            self._build()
            self.app.toast(BAND_SETS[self.band_index][1])
        elif item.label == "Adapter / status":
            self.app.push(TextScreen(self.app, "Recon status",
                                     _status_lines(self.app), "Recon / Status"))

    # ------------------------------------------------------------------
    def _start(self) -> None:
        bands = BAND_SETS[self.band_index][0]

        def work(job):
            if self.app.sim:
                job.log("+ simulator recon started")
                return recon.sim_scanner()
            mon, created, error = recon.ensure_monitor()
            if not mon:
                job.log("!" + error)
                return None
            job.log(f"+ monitor interface {mon}")
            scanner = recon.ReconScanner(mon, created_from=created, bands=bands)
            try:
                scanner.start()
            except Exception as exc:  # noqa: BLE001 - hardware failure
                job.log("!" + str(exc))
                if created:
                    try:
                        recon.run(["airmon-ng", "stop", mon], timeout=25)
                    except Exception:
                        pass
                return None
            job.log("+ hopping " + ", ".join(str(c) for c in scanner.channels))
            job.log("+ passive capture running; no frames are transmitted")
            return scanner

        self.start("Recon start", work, on_done=self._started, timeout=45)

    def _started(self, scanner) -> None:
        if scanner is None:
            self.app.toast("recon failed to start")
            self._build()
            return
        old = _scanner(self.app)
        if old is not None and old is not scanner:
            try:
                old.stop()
            except Exception:
                pass
        self.app.recon_scanner = scanner
        self.app.toast("recon running")
        self._build()

    def _stop(self) -> None:
        scanner = _scanner(self.app)
        if scanner is None:
            return
        try:
            scanner.stop()
        except Exception as exc:  # noqa: BLE001
            self.app.toast(f"stop: {exc}")
        self.app.recon_scanner = None
        self.app.toast("recon stopped")
        self._build()

    def _cached(self) -> None:
        networks = wifi.cached_networks()
        if not networks:
            self.app.toast("no cached Wi-Fi scan results")
            return
        scanner = recon.ReconScanner("cache")
        scanner.load_cached(networks)
        old = _scanner(self.app)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
        self.app.recon_scanner = scanner
        self.app.toast(f"{len(networks)} cached APs loaded")
        self._build()

    def _export(self) -> None:
        scanner = _scanner(self.app)
        if scanner is None:
            self.app.toast("no recon data to export")
            return
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = Path(self.app.paths.data) / "recon" / f"recon-{stamp}.json"

        def work(job):
            target = scanner.export(path)
            job.log(f"+ wrote {target}")
            job.progress(1.0, "done")
            return target

        self.start("Recon export", work,
                   on_done=lambda target: self.app.toast(f"saved {Path(target).name}"),
                   timeout=20)

    def hints(self):
        return [("up/down", "Move"), ("enter", "Open"), ("r", "Reload"), ("esc", "Back")]


class ReconAPScreen(ListScreen):
    title = "Access Points"
    breadcrumb = "Recon / Access points"
    empty_text = "No access points yet. Start recon or load cached APs."

    def __init__(self, app):
        super().__init__(app)
        self._last = 0.0
        self._build()

    def on_enter(self) -> None:
        self.refresh()

    def _rows(self):
        snap = _snapshot(self.app)
        return snap["aps"] if snap else []

    def _build(self) -> None:
        rows = self._rows()
        self.subtitle = f"{len(rows)} access points"
        self.set_items([
            MenuItem(row.display, row.detail, status="available", data=row, icon="wifi")
            for row in rows
        ], keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_tick(self, now: float) -> bool:
        if super().on_tick(now):
            return True
        if now - self._last >= 2.0:
            self._last = now
            self.refresh()
            return True
        return False

    def on_activate(self, item: MenuItem) -> None:
        self.app.push(ReconAPDetailScreen(self.app, item.data))


class ReconAPDetailScreen(ListScreen):
    breadcrumb = "Recon / AP"

    def __init__(self, app, ap: recon.AP):
        super().__init__(app)
        self.ap = ap
        self.title = ap.ssid or "<hidden>"
        self.subtitle = f"{ap.bssid}  ch{ap.channel or '?'}  {ap.security}"
        items = [
            MenuItem("Clients", f"{len(ap.clients)} observed", status="available", icon="usb"),
            MenuItem("Target actions", "SCALPEL + payloads", status="available", icon="code",
                     meta={"active": True}),
            MenuItem("AP details", "signal / packets", status="available", icon="logs"),
            MenuItem("Client probe SSIDs", "seen from clients",
                     status="available", icon="net"),
        ]
        self.set_items(items, keep=False)

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "Clients":
            self.app.push(ReconClientScreen(self.app, self.ap.bssid))
        elif item.label == "Target actions":
            from .wifi_target import WifiTargetScreen
            self.app.push(WifiTargetScreen(self.app, _target(self.ap)))
        elif item.label == "AP details":
            self.app.push(TextScreen(self.app, "AP details", _ap_lines(self.ap),
                                     "Recon / AP"))
        elif item.label == "Client probe SSIDs":
            self.app.push(ReconSSIDScreen(self.app, self.ap.clients))


class ReconClientScreen(ListScreen):
    title = "Clients"
    breadcrumb = "Recon / Clients"
    empty_text = "No clients observed yet."

    def __init__(self, app, bssid: str = ""):
        super().__init__(app)
        self.bssid = (bssid or "").lower()
        self._last = 0.0
        self._build()

    def on_enter(self) -> None:
        self.refresh()

    def _rows(self):
        snap = _snapshot(self.app)
        rows = snap["clients"] if snap else []
        if self.bssid:
            rows = [row for row in rows if row.bssid == self.bssid]
        return rows

    def _build(self) -> None:
        rows = self._rows()
        self.subtitle = (f"{len(rows)} clients on {self.bssid}" if self.bssid
                         else f"{len(rows)} clients tracked")
        self.set_items([
            MenuItem(row.display, row.detail, status="available", data=row, icon="usb")
            for row in rows
        ], keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_tick(self, now: float) -> bool:
        if super().on_tick(now):
            return True
        if now - self._last >= 2.0:
            self._last = now
            self.refresh()
            return True
        return False

    def on_activate(self, item: MenuItem) -> None:
        self.app.push(TextScreen(self.app, "Client", _client_lines(item.data),
                                 "Recon / Client"))


class ReconSSIDScreen(ListScreen):
    title = "Probed SSIDs"
    breadcrumb = "Recon / Probes"
    empty_text = "No probe requests observed yet."

    def __init__(self, app, clients: set[str] | None = None):
        super().__init__(app)
        self.clients = {c.lower() for c in clients} if clients else set()
        self._last = 0.0
        self._build()

    def on_enter(self) -> None:
        self.refresh()

    def _rows(self):
        snap = _snapshot(self.app)
        rows = snap["ssids"] if snap else []
        if self.clients:
            rows = [row for row in rows if row.clients & self.clients]
        return rows

    def _build(self) -> None:
        rows = self._rows()
        self.subtitle = f"{len(rows)} networks requested by clients"
        self.set_items([
            MenuItem(row.display, row.detail, status="available", data=row, icon="net")
            for row in rows
        ], keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_tick(self, now: float) -> bool:
        if super().on_tick(now):
            return True
        if now - self._last >= 2.0:
            self._last = now
            self.refresh()
            return True
        return False

    def on_activate(self, item: MenuItem) -> None:
        row = item.data
        self.app.push(TextScreen(self.app, "Probed SSID", [
            "# probed network",
            f"ssid       {row.ssid or '<broadcast>'}",
            f"probes     {row.count}",
            f"clients    {len(row.clients)}",
            f"last seen  {_stamp(row.last_seen)}",
            "",
            "# clients",
        ] + sorted(row.clients), "Recon / Probe"))


class ReconGraphScreen(Screen):
    title = "Recon Traffic"
    breadcrumb = "Recon / Graph"
    subtitle = "Packets per second and discovered devices."

    def __init__(self, app):
        super().__init__(app)

    def hints(self):
        return [("up/down", "Move"), ("esc", "Back")]

    def on_tick(self, now: float) -> bool:
        return True

    def draw_body(self, c: Canvas) -> None:
        snap = _snapshot(self.app)
        x0, y0, x1, y1 = self.body_rect()
        if not snap:
            c.text(((x0 + x1) // 2, y0 + 16), "No recon data.",
                   theme.BODY_FONT, theme.TEXT_FAINT, anchor="ma")
            return
        if snap["errors"]:
            c.text((x0, y0), c.fit("!" + snap["errors"][-1], x1 - x0, theme.SMALL_FONT),
                   theme.SMALL_FONT, theme.RED)
        else:
            state = (f"{snap['pps']} pps   {len(snap['aps'])} APs   "
                     f"{len(snap['clients'])} clients   {snap['packets']} frames")
            c.text((x0, y0), c.fit(state, x1 - x0, theme.SMALL_FONT),
                   theme.SMALL_FONT, theme.ACCENT, bold=True)
        history = snap["history"][-70:]
        chart_top = y0 + 18
        chart_bottom = y1 - 4
        if chart_bottom - chart_top < 20 or not history:
            return
        peak = max(1, max(item["pps"] for item in history))
        width = max(1, (x1 - x0) // max(1, len(history)))
        for index, item in enumerate(history):
            x = x0 + index * width
            height = int((chart_bottom - chart_top) * item["pps"] / peak)
            colour = theme.ACID if index == len(history) - 1 else theme.ACCENT_DIM
            c.rect((x, chart_bottom - height, x + max(1, width - 1), chart_bottom),
                   fill=colour)
        c.text((x0, chart_bottom + 1), f"peak {peak} pps",
               theme.SMALL_FONT, theme.TEXT_FAINT)
        c.line((x0, chart_top, x1, chart_top), fill=theme.LINE_SOFT)


# ---------------------------------------------------------------------------
def _target(ap: recon.AP) -> dict:
    return {
        "kind": "wifi", "source": "recon", "ssid": ap.ssid,
        "bssid": ap.bssid, "channel": ap.channel,
        "frequency": ap.frequency or "",
        "security": ap.security, "signal_dbm": ap.dbm,
        "signal_percent": ap.signal, "vendor": ap.vendor,
        "clients": len(ap.clients),
    }


def _ap_lines(ap: recon.AP) -> list[str]:
    return [
        "# access point",
        f"ssid       {ap.ssid or '<hidden>'}",
        f"bssid      {ap.bssid}",
        f"vendor     {ap.vendor or 'unknown'}",
        f"channel    {ap.channel or '?'}",
        f"frequency  {ap.frequency or '?'} MHz",
        f"signal     {ap.signal}%  ({ap.dbm if ap.dbm is not None else '?'} dBm)",
        f"security   {ap.security}",
        f"frames     {ap.packets}",
        f"beacons    {ap.beacons}",
        f"clients    {len(ap.clients)}",
        f"first      {_stamp(ap.first_seen)}",
        f"last       {_stamp(ap.last_seen)}",
        "",
        "# clients",
    ] + (sorted(ap.clients) or ["none"])


def _client_lines(row: recon.Client) -> list[str]:
    return [
        "# client",
        f"mac        {row.mac}",
        f"vendor     {row.vendor or 'unknown'}",
        f"randomized {row.random}",
        f"signal     {row.signal}%  ({row.dbm if row.dbm is not None else '?'} dBm)",
        f"channel    {row.channel or '?'}",
        f"bssid      {row.bssid or 'unassociated'}",
        f"ssid       {row.ssid or 'unknown'}",
        f"frames     {row.packets}",
        f"probes     {row.probes}",
        f"first      {_stamp(row.first_seen)}",
        f"last       {_stamp(row.last_seen)}",
        "",
        "# probed networks",
    ] + (sorted(row.probed_ssids) or ["none"])


def _status_lines(app) -> list[str]:
    snap = _snapshot(app)
    mon_ok, mon_note = (True, "simulator") if app.sim else recon.monitor_status()
    lines = [
        "# recon status",
        f"monitor    {mon_ok}  {mon_note}",
    ]
    if snap:
        lines += [
            f"mode       {snap['mode']}",
            f"interface  {snap['iface']}",
            f"running    {snap['running']}",
            f"elapsed    {int(snap['elapsed'])}s",
            f"packets    {snap['packets']}",
            f"revision   {snap['revision']}",
        ]
        if snap["errors"]:
            lines += ["", "# errors"] + snap["errors"]
    else:
        lines += ["", "No recon data loaded."]
    lines += [
        "",
        "Recon is passive: it receives beacons, probe",
        "requests, association frames and data frames.",
        "It does not transmit probes, deauth or data.",
        "",
        "The internal BCM43439 wlan0 cannot monitor.",
        "Use the AWUS036ACS or another monitor adapter.",
    ]
    return lines
