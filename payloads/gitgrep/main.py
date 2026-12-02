"""CINDER wrapper for GITGREP (read-only secret hunter)."""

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
    query = str(args.get("query", "")).strip()
    if not query:
        api.log("!enter a GitHub user/org/repo, URL, or local path")
        return 2
    if api.dry_run():
        api.log(f"dry-run: would scan {query}; no network or git history access")
        return 0

    here = Path(__file__).resolve().parent
    argv = [sys.executable, str(here / "gitgrep.py"), "--loot", str(api.data_dir())]
    local = Path(query).expanduser()
    if local.exists():
        argv += ["--local", str(local)]
    else:
        argv.append(query)
    if str(args.get("history", "no")).strip().lower() in ("yes", "y", "true", "1", "on"):
        argv.append("--history")

    api.log("$ gitgrep " + query)
    code = subprocess.call(argv, cwd=str(here))
    api.log(f"# exit {code}; reports are in {api.data_dir()}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
