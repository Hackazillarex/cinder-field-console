"""CINDER wrapper for MIRRORCAST (cast/print discovery and honeypot)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import cinder_api as api

MODES = {"scan", "honeypot", "castjack", "ifaces"}


def _args() -> dict:
    try:
        value = json.loads(os.environ.get("CINDER_ARGS", "{}"))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def main() -> int:
    args = _args()
    mode = str(args.get("mode", "scan")).strip().lower()
    if mode not in MODES:
        api.log("!mode must be scan, honeypot, castjack or ifaces")
        return 2
    iface = str(args.get("iface", "wlan0")).strip() or "wlan0"
    try:
        seconds = int(str(args.get("seconds", "30")).strip())
    except ValueError:
        api.log("!seconds must be a whole number")
        return 2
    seconds = max(0, min(300, seconds))
    name = str(args.get("name", "Living Room TV")).strip() or "Living Room TV"
    url = str(args.get("url", "")).strip()

    if mode == "castjack" and not url:
        api.log("!castjack needs a media URL")
        return 2
    if api.dry_run() and mode in ("honeypot", "scan"):
        api.log(f"dry-run: would run MIRRORCAST {mode} on {iface}; no discovery or bait sockets opened")
        return 0

    here = Path(__file__).resolve().parent
    argv = [sys.executable, str(here / "mirrorcast.py"), mode]
    if mode != "ifaces":
        argv += ["--loot", str(api.data_dir()), "--iface", iface]
    if mode == "honeypot":
        argv += ["--name", name, "--duration", str(seconds)]
    elif mode == "scan":
        argv += ["--seconds", str(seconds or 20)]
    elif mode == "castjack":
        argv += ["--url", url, "--seconds", str(seconds or 20)]
        if api.dry_run():
            argv.append("--dry-run")

    api.log("$ mirrorcast " + " ".join(argv[2:]))
    code = subprocess.call(argv, cwd=str(here))
    api.log(f"# exit {code}; loot is in {api.data_dir()}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
