"""Infrared receive / send via LIRC.

Receiving uses mode2 and is passive.  Sending is an active, local radio
action: it needs confirmation and a loaded lircd remote database.  When the
image has no remotes the send path is shown as unavailable instead of
pretending to work.
"""

from __future__ import annotations

from ..hardware import ir
from ..ui.widgets import MenuItem
from .base import ListScreen, TextScreen
from .run import run_output


class IRScreen(ListScreen):
    title = "Infrared"
    breadcrumb = "Infrared"
    subtitle = "Raw receive via mode2. Sending needs lircd remotes and confirmation."

    def on_enter(self) -> None:
        self._build()

    def _build(self) -> None:
        recv_ok, recv_why = ir.can_receive()
        send_ok, send_why = ir.can_send()
        remotes = ir.remotes()
        items = [
            MenuItem("Receive raw", "8s, passive", status="available" if recv_ok else "unavailable",
                     enabled=recv_ok, reason=recv_why, icon="ir"),
            MenuItem("Send remote key", status="available" if send_ok else "unavailable",
                     enabled=send_ok, reason=send_why, icon="ir",
                     detail=(f"ACTIVE · {len(remotes)} remotes" if send_ok else send_why)),
            MenuItem("Remotes", f"{len(remotes)} loaded", status="available", icon="logs"),
            MenuItem("Device status", "lirc devices", status="available", icon="shield"),
            MenuItem("Capability", "honest report", status="unverified", icon="settings"),
        ]
        self.set_items(items, keep=True)

    def refresh(self) -> None:
        self._build()
        self.app.invalidate()

    def on_activate(self, item: MenuItem) -> None:
        if item.label == "Receive raw":
            run_output(self.app, "IR receive",
                       lambda job: self._receive(job), "Infrared / Receive", timeout=14)
        elif item.label == "Send remote key":
            remotes = ir.remotes()
            if not remotes:
                self.app.toast("No lircd remotes loaded")
                return
            self.app.prompt("IR send", "Remote name", remotes[0], self._ask_key)
        elif item.label == "Remotes":
            remotes = ir.remotes()
            self.app.push(TextScreen(self.app, "IR remotes", [
                "# loaded remotes",
            ] + (remotes or ["none", "", "Install a remote .conf under /etc/lirc/lircd.conf.d/", "and restart lircd."]),
                "Infrared / Remotes"))
        elif item.label == "Device status":
            self.app.push(TextScreen(self.app, "IR status", ir.lines(), "Infrared / Status"))
        elif item.label == "Capability":
            self.app.push(TextScreen(self.app, "IR capability", ir.lines() + [
                "",
                "# note",
                "The LIRC path has not been exercised on",
                "physical CardputerZero hardware by this",
                "build.  See docs/compatibility.md.",
            ], "Infrared / Capability"))

    def _ask_key(self, remote: str) -> None:
        remote = remote.strip()
        if not remote:
            return
        remotes = ir.remotes()
        if remote not in remotes:
            self.app.toast(f"Unknown remote: {remote[:24]}")
            return
        self.app.prompt("IR send", f"Key for {remote}", "", lambda key: self._send(remote, key))

    def _send(self, remote: str, key: str) -> None:
        key = key.strip()
        if not key:
            return
        self.app.require_active(
            "", f"Send IR key '{key}' with remote '{remote}'.",
            lambda: self._do_send(remote, key),
        )

    def _do_send(self, remote: str, key: str) -> None:
        def work(job):
            code = ir.send(remote, key, job)
            job.progress(1.0, "done")
            return code

        run_output(self.app, f"IR {remote}/{key}", work, "Infrared / Send", timeout=12)

    @staticmethod
    def _receive(job) -> int:
        code = ir.receive(8, job)
        job.progress(1.0, "done")
        return code
