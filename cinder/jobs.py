"""Background jobs with cancellation, timeout and bounded output."""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from typing import Callable

MAX_LINES = 2000


class Job:
    def __init__(self, label: str, fn: Callable[["Job"], object], timeout: float | None = None):
        self.label = label
        self.fn = fn
        self.timeout = timeout
        self.lines: list[str] = []
        self.result: object = None
        self.error: str = ""
        self.progress_value: float = 0.0
        self.progress_text: str = ""
        self.done = False
        self.cancelled = False
        self.cancel_event = threading.Event()
        self.started = time.monotonic()
        self._thread = threading.Thread(target=self._run, name=f"cinder-{label}", daemon=True)

    def start(self) -> "Job":
        self._thread.start()
        return self

    def _run(self) -> None:
        try:
            if self.timeout:
                watchdog = threading.Timer(self.timeout, self._timeout)
                watchdog.daemon = True
                watchdog.start()
            self.result = self.fn(self)
        except Exception as exc:  # a broken adapter must not kill the UI
            self.error = f"{type(exc).__name__}: {exc}"
            self.log("!" + self.error)
        finally:
            self.done = True

    def _timeout(self) -> None:
        if not self.done:
            self.cancelled = True
            self.error = f"timed out after {self.timeout:.0f}s"
            self.cancel_event.set()
            self.log("!" + self.error)
            self.done = True

    def log(self, line: str) -> None:
        self.lines.append(str(line))
        if len(self.lines) > MAX_LINES:
            del self.lines[:len(self.lines) - MAX_LINES]

    def progress(self, fraction: float, text: str = "") -> None:
        self.progress_value = max(0.0, min(1.0, float(fraction)))
        if text:
            self.progress_text = str(text)[:60]

    def cancel(self) -> None:
        self.cancelled = True
        self.cancel_event.set()
        self.log("!cancelled")

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.started


def stream_command(job: Job, argv: list[str], timeout: float = 30.0,
                   env: dict[str, str] | None = None, cwd: str | None = None) -> int:
    """Run a command, streaming stdout+stderr into the job, with a hard kill."""
    job.log("$ " + " ".join(argv))
    try:
        proc = subprocess.Popen(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            errors="replace",
            env=env,
            cwd=cwd,
            start_new_session=True,
        )
    except FileNotFoundError:
        job.log(f"!{argv[0]}: not found")
        return 127
    except OSError as exc:
        job.log(f"!{exc}")
        return 126
    deadline = time.monotonic() + timeout
    assert proc.stdout is not None
    try:
        while True:
            line = proc.stdout.readline()
            if line:
                job.log(line.rstrip("\n"))
            if job.cancel_event.is_set():
                _kill(proc)
                job.log("!terminated")
                return 130
            if proc.poll() is not None:
                break
            if time.monotonic() > deadline:
                _kill(proc)
                job.log(f"!timed out after {timeout:.0f}s")
                return 124
            if not line:
                time.sleep(0.02)
        return proc.wait(timeout=2)
    finally:
        try:
            proc.stdout.close()
        except OSError:
            pass


def _kill(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except OSError:
        try:
            proc.terminate()
        except OSError:
            return
    try:
        proc.wait(timeout=1.5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass
