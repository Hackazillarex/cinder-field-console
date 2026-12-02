"""CINDER wrapper for PWRLVL9000 (token-gated pentest web console)."""

from __future__ import annotations

import json
import os
import secrets
import socket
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


def _lan_ip() -> str:
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        finally:
            probe.close()
    except OSError:
        return "127.0.0.1"


def main() -> int:
    args = _args()
    bind = str(args.get("bind", "lan")).strip().lower()
    host = "127.0.0.1" if bind in ("local", "localhost", "127.0.0.1") else "0.0.0.0"
    allow_shell = str(args.get("allow_shell", "no")).strip().lower() in (
        "yes", "y", "true", "1", "on")
    try:
        port = int(str(args.get("port", "9000")).strip())
    except ValueError:
        api.log("!port must be a whole number")
        return 2
    if not 8000 <= port <= 65535:
        api.log("!port must be between 8000 and 65535")
        return 2

    if api.dry_run():
        api.log(f"dry-run: would serve PWRLVL9000 on {host}:{port}; no listener or tools started")
        return 0

    token = secrets.token_urlsafe(12)
    data = api.data_dir()
    handshakes = data / "handshakes"
    handshakes.mkdir(parents=True, exist_ok=True)
    here = Path(__file__).resolve().parent

    env = os.environ.copy()
    env.update({
        "WEBUI_PORT": str(port),
        "PWRLVL_BIND": host,
        "PWRLVL_TOKEN": token,
        "PWRLVL_ALLOW_SHELL": "1" if allow_shell else "0",
        "LOOT_DIR": str(data),
        "HANDSHAKE_DIR": str(handshakes),
        "PYTHONUNBUFFERED": "1",
    })

    shown = _lan_ip() if host == "0.0.0.0" else "127.0.0.1"
    api.log(f"+ open http://{shown}:{port}/?token={token}")
    api.log("+ token is required for API and event calls; root shell "
            + ("ENABLED" if allow_shell else "disabled"))
    api.log("+ press Esc / stop to end the server")
    code = subprocess.call([sys.executable, str(here / "server.py")],
                           cwd=str(here), env=env)
    api.log(f"# server exit {code}; loot is in {data}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
