"""ZillaScan — multi-mode recon scanner for CINDER.

Wraps the zillascan CLI tool with recon, discovery, red team, and extinction
modes. Output is saved to the payload data directory.

By Hackazillarex
"""

from __future__ import annotations

import json
import os
import shutil

import cinder_api as api

VALID_MODES = ("recon", "discovery", "redteam", "extinction")


def main() -> int:
    try:
        args = json.loads(os.environ.get("CINDER_ARGS", "{}"))
    except ValueError:
        args = {}

    target = str(args.get("target", "")).strip()
    mode = str(args.get("mode", "recon")).strip().lower()

    if not target:
        api.log("!target is required")
        return 2

    if mode not in VALID_MODES:
        api.log(f"!invalid mode: {mode} (use: {', '.join(VALID_MODES)})")
        return 2

    if not shutil.which("zillascan"):
        api.log("!zillascan not found — install it first")
        return 2

    if api.dry_run():
        api.log(f"dry-run: would run zillascan --mode {mode} --yes {target}")
        return 0

    try:
        api.require_active(target)
    except api.ActiveDenied as exc:
        api.log(f"!active denied: {exc}")
        return 3
    except api.ScopeError as exc:
        api.log(f"!scope blocked: {exc}")
        return 4

    api.log(f"# ZillaScan ({mode}) on {target}")
    api.progress(10, f"scanning {target}")

    result = api.run(
        ["zillascan", "--mode", mode, "--yes", target],
        timeout=550,
    )

    if result.ok:
        api.log(result.stdout[-2000:] if len(result.stdout) > 2000 else result.stdout)
        api.write_text(f"zillascan_{mode}_{target}.txt", result.stdout)
        api.log(f"+ saved results to data dir")
    else:
        api.log(f"!zillascan exited {result.returncode}")
        if result.stderr:
            api.log(result.stderr[:500])

    # Copy any report files zillascan may have dropped in /tmp
    import glob
    for f in glob.glob(f"/tmp/*{target}*"):
        name = os.path.basename(f)
        try:
            with open(f) as fh:
                api.write_text(name, fh.read())
            api.log(f"+ copied report: {name}")
        except Exception:
            pass

    api.progress(100, "done")
    return 0 if result.ok else 5


if __name__ == "__main__":
    raise SystemExit(main())
