"""Input manager: chooses evdev on the device, simulator on the host."""

from __future__ import annotations

from .evdev_source import EvdevKeyboard
from .keys import MODIFIERS, KeyEvent
from .sim_source import SimInput


class InputManager:
    def __init__(self, sim: bool = False, stdin: bool = False):
        self.sim = sim
        self.source = SimInput(stdin=stdin) if sim else EvdevKeyboard()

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

    def poll(self, timeout: float = 0.1) -> list[KeyEvent]:
        return [e for e in self.source.poll(timeout) if e.key not in MODIFIERS or e.key in ("shift", "ctrl", "alt")]

    def close(self) -> None:
        self.source.close()
