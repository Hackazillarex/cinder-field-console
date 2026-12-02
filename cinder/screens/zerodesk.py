"""ZeroDesk browser desktop: status, service control and installer."""

from __future__ import annotations

from ..hardware import zerodesk
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen
from .run import run_output


class ZeroDeskScreen(ListScreen):
    title = "ZeroDesk"
    breadcrumb = "ZeroDesk"
    subtitle = "CardputerZero desktop in your browser."

    def on_enter(self) -> None:
        self._build()

    def _build(self) -> None:
        found = self.app.sim or zerodesk.installed()
        running = False if self.app.sim else zerodesk.active()
        version = "simulator" if self.app.sim else (zerodesk.version() or "not installed")
        items = [
            MenuItem("Service", "active" if running else ("stopped" if found else "not installed"),
                     status="available" if found else "unavailable",
                     icon="shield"),
            MenuItem("Address",
                     zerodesk.address().replace("http://", "") if found else "not installed",
                     status="available" if found else "unavailable", icon="net"),
            MenuItem("Stop service" if running else "Start service",
                     "systemctl", status="available" if found else "unavailable",
                     enabled=found, reason="ZeroDesk is not installed", icon="power"),
            MenuItem("Restart service", "systemctl restart",
                     status="available" if found else "unavailable",
                     enabled=found, reason="ZeroDesk is not installed", icon="power"),
            MenuItem("Service log", "journalctl", status="available" if found else "unavailable",
                     enabled=found, reason="ZeroDesk is not installed", icon="logs"),
            MenuItem("Install / update", "GitHub release", status="available",
                     icon="net", meta={"active": True}),
            MenuItem("Version", version, status="available", icon="settings"),
            MenuItem("About ZeroDesk", "browser desktop", status="available", icon="help"),
        ]
        self.set_items(items, keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_activate(self, item: MenuItem) -> None:
        if self.app.sim:
            self.app.toast("simulator: ZeroDesk service not touched")
            return
        if item.label in ("Start service", "Stop service", "Restart service"):
            action = {"Start service": "start", "Stop service": "stop",
                      "Restart service": "restart"}[item.label]
            self.app.confirm("ZeroDesk", f"Run systemctl {action} zerodesk-cp0?",
                             action.title(), lambda: self._control(action), danger=action != "start")
        elif item.label == "Service log":
            run_output(self.app, "ZeroDesk log",
                       lambda job: _log_job(job), "ZeroDesk / Log", timeout=20)
        elif item.label == "Install / update":
            self.app.require_active(
                "", "Download the latest ZeroDesk for CP0 .deb from GitHub and "
                    "install it with apt-get. This changes installed packages and "
                    "restarts the ZeroDesk service.", self._install)
        elif item.label == "Address":
            self.app.push(TextScreen(self.app, "ZeroDesk address", _address_lines(),
                                     "ZeroDesk / Address"))
        elif item.label == "About ZeroDesk":
            self.app.push(TextScreen(self.app, "About ZeroDesk", [
                "# ZeroDesk for CP0",
                "A desktop, Finder, Terminal, App Store and",
                "hardware windows for the CardputerZero,",
                "opened from a computer or phone browser.",
                "",
                "Project: github.com/richardhxwang/ZeroDesk",
                "Package: zerodesk-cp0",
                "",
                "CINDER manages the service and can install",
                "the latest release; the ZeroDesk UI itself",
                "runs in your browser, not on this screen.",
            ], "ZeroDesk / About"))

    def _control(self, action: str) -> None:
        def work(job):
            ok, message = zerodesk.control(action)
            job.log(("+ " if ok else "!") + message)
            job.progress(1.0, "done")
            return ok

        self.start(f"ZeroDesk {action}", work,
                   on_done=lambda ok: (self.app.toast(
                       f"ZeroDesk {action} {'ok' if ok else 'failed'}"), self._build()),
                   timeout=45)

    def _install(self) -> None:
        def work(job):
            ok, message = zerodesk.install_latest(self.app.paths.cache, job)
            job.log(("+ " if ok else "!") + message)
            job.progress(1.0, "done")
            return ok

        self.start("ZeroDesk install", work,
                   on_done=lambda ok: (self.app.toast(
                       "ZeroDesk installed" if ok else "ZeroDesk install failed"),
                       self._build()), timeout=360)


def _log_job(job) -> int:
    for line in zerodesk.logs():
        job.log(line)
    job.progress(1.0, "done")
    return 0


def _address_lines() -> list[str]:
    return [
        "# ZeroDesk address",
        f"this device  {zerodesk.address()}",
        "local name   http://zerodesk.local",
        "             http://cardputerzero.local",
        "",
        "Open the address in a browser on the same",
        "network. The first connection asks to confirm",
        "on the CardputerZero screen or with a sign-in",
        "code from zerodesk.cc.",
        "",
        "Port 80 and 8686 are served by zerodesk-cp0.",
        "CINDER keeps its own UI on the device screen.",
    ]
