"""Input manager: chooses evdev on the device, simulator on the host."""

from __future__ import annotations

from .evdev_source import EvdevKeyboard
from .keys import MODIFIERS, KeyEvent
from .sim_source import SimInput


class InputManager:
    def __init__(self, sim: bool = False, stdin: bool = False):
        self.sim = sim
        self.source = SimInput(stdin=stdin) if sim else EvdevKeyboard()
        self.virtual: list = []

    @property
    def available(self) -> bool:
        if self.sim:
            return True
        return getattr(self.source, "available", False)

    @property
    def name(self) -> str:
        if self.sim:
            return "simulator"
        return getattr(self.source, "name", "") or "no keyboard"

    @property
    def sym_active(self) -> bool:
        return bool(getattr(self.source, "sym_active", False))

    @property
    def sym_locked(self) -> bool:
        return bool(getattr(self.source, "sym_locked", False))

    def attach(self, source) -> None:
        """Add a virtual event source (for example the web UI key queue)."""
        if source not in self.virtual:
            self.virtual.append(source)

    def detach(self, source) -> None:
        try:
            self.virtual.remove(source)
        except ValueError:
            pass

    def poll(self, timeout: float = 0.1) -> list[KeyEvent]:
        events: list[KeyEvent] = []
        for source in list(self.virtual):
            try:
                events.extend(source.poll(0))
            except Exception:
                pass
        # Do not wait on the physical keyboard when a web key is already
        # queued; this keeps browser input at the same latency as evdev.
        try:
            events.extend(self.source.poll(0 if events else timeout))
        except Exception:
            pass
        return [e for e in events
                if e.key not in MODIFIERS or e.key in ("shift", "ctrl", "alt")]

    def close(self) -> None:
        for source in list(self.virtual):
            try:
                source.close()
            except Exception:
                pass
        self.virtual.clear()
        self.source.close()
