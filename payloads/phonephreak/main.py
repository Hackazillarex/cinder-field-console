"""CINDER wrapper for PHONEPHREAK (offline phone-number OSINT)."""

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
    number = str(args.get("number", "")).strip()
    if not number:
        api.log("!enter a phone number")
        return 2

    here = Path(__file__).resolve().parent
    argv = [sys.executable, str(here / "phonephreak.py"), number,
            "--loot", str(api.data_dir())]
    api.log("$ phonephreak " + number)
    code = subprocess.call(argv, cwd=str(here))
    api.log(f"# exit {code}; reports are in {api.data_dir()}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
