#!/usr/bin/env python3
"""End-to-end simulator smoke flow.

This is not a hardware test.  It exercises the real screen stack and payload
runner in simulator mode, without opening a framebuffer, an input device or a
network socket:

    home -> payloads -> self-test dry run -> active confirmation -> cancel

Exit status is non-zero if any step fails.  Run it from the repository root:

    python tools/smoke_flow.py
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cinder.app import App  # noqa: E402
from cinder.input.keys import KeyEvent  # noqa: E402
from cinder.payloads.store import PayloadStore  # noqa: E402
from cinder.screens.dialogs import DialogScreen, OutputScreen  # noqa: E402
from cinder.screens.home import MODULES, HomeScreen  # noqa: E402
from cinder.screens.payloads import PayloadDetailScreen, PayloadsScreen  # noqa: E402


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  ok  {message}")


def wait_for_output(app: App, timeout: float = 15.0) -> OutputScreen:
    screen = app.screen
    check(isinstance(screen, OutputScreen), "dry run opened an output screen")
    deadline = time.monotonic() + timeout
    while screen.running and time.monotonic() < deadline:
        screen.on_tick(time.monotonic())
        time.sleep(0.02)
    check(not screen.running, "dry run finished before the timeout")
    return screen


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="cinder-smoke-") as tmp:
        app = App(sim=True, data_dir=Path(tmp))
        try:
            print("1. dashboard")
            app.replace_root(HomeScreen(app))
            app.draw()
            home = app.screen
            check(home.index == 0, "dashboard rendered with the first tile selected")
            check(app.canvas.image.size == (320, 170), "framebuffer canvas is 320x170")
            # The home screen is a category carousel; select the module by
            # key so the smoke flow does not depend on deck ordering.
            home.select_key("payloads")
            app.draw()
            check(MODULES[home.index][0] == "payloads",
                  "carousel navigation reached Payloads")
            home.on_key(KeyEvent("enter"))
            check(isinstance(app.screen, PayloadsScreen), "Enter opened the payload list")
            app.draw()

            print("2. self-test dry run")
            store = PayloadStore(app.paths)
            selftest = next(p for p in store.scan() if p.id == "payload-selftest")
            detail = PayloadDetailScreen(app, store, selftest)
            app.push(detail)
            app.draw()
            detail._start_run(dry_run=True)
            output = wait_for_output(app)
            text = "\n".join(output.lines)
            check("dry-run: True" in text, "the runner announced dry-run mode")
            check("active guard fired as expected" in text, "the SDK active guard fired")
            check(output.status == "done", "self-test exited cleanly")
            app.pop()  # output -> detail

            print("3. active confirmation and cancel")
            active = next(p for p in store.scan() if p.id == "tls-expiry")
            active_detail = PayloadDetailScreen(app, store, active)
            app.push(active_detail)
            app.draw()
            active_detail._launch(dry_run=False, values={"host": "10.0.0.1"})
            dialog = app.screen
            check(isinstance(dialog, DialogScreen), "active run asked for confirmation")
            check(dialog.choice == 0, "the safe choice is selected first")
            check(app.tx_count == 0, "nothing was transmitted before confirmation")
            dialog.on_key(KeyEvent("esc"))
            check(app.screen is active_detail, "cancel returned to the payload detail")
            check(active_detail.job is None, "cancel did not start a payload job")
            check(app.tx_count == 0, "cancel did not increment the TX counter")
            app.draw()

            print("4. interaction state")
            check(app.log.path.exists(), "session log was created")
            print("smoke flow passed")
            return 0
        finally:
            try:
                app.shutdown()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
