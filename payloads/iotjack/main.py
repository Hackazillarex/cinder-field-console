"""CINDER wrapper for IoTJACK discovery (read-only LAN fingerprinting)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import cinder_api as api


def _args() -> dict:
    try:
        value = json.loads(os.environ.get("CINDER_ARGS", "{}"))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def main() -> int:
    args = _args()
    iface = str(args.get("iface", "wlan0")).strip() or "wlan0"
    profile = str(args.get("profile", "fast")).strip().lower()
    if profile not in ("fast", "full"):
        api.log("!profile must be fast or full")
        return 2
    try:
        cidr = int(str(args.get("cidr", "24")).strip())
    except ValueError:
        api.log("!CIDR prefix must be a whole number")
        return 2
    if not 16 <= cidr <= 30:
        api.log("!CIDR prefix must be between 16 and 30")
        return 2
    if api.dry_run():
        api.log(f"dry-run: would scan {iface} /{cidr} ({profile}); no probes sent")
        return 0

    here = Path(__file__).resolve().parent
    argv = [sys.executable, str(here / "iotjack.py"), "scan",
            "--iface", iface, "--loot", str(api.data_dir()),
            "--profile", profile, "--cidr", str(cidr)]
    api.log(f"$ iotjack scan {iface} /{cidr} ({profile})")
    code = subprocess.call(argv, cwd=str(here))
    api.log(f"# exit {code}; results are in {api.data_dir()}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
