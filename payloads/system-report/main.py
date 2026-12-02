import datetime
import platform
import shutil
import socket
from pathlib import Path

import cinder_api as api


def meminfo():
    values = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, raw = line.split(":", 1)
            values[key] = raw.strip()
    except OSError:
        pass
    return values


def main():
    api.log("collecting read-only system facts")
    api.progress(10, "host")
    lines = [
        "# CINDER system report",
        f"time      {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"host      {socket.gethostname()}",
        f"kernel    {platform.release()}",
        f"machine   {platform.machine()}",
        f"python    {platform.python_version()}",
        f"disk      {shutil.disk_usage('/').free // (1024*1024)} MiB free on /",
    ]
    api.progress(40, "memory")
    mem = meminfo()
    lines.append(f"memory    {mem.get('MemAvailable', '?')} available / {mem.get('MemTotal', '?')} total")
    temp = None
    for path in sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")):
        try:
            temp = int(path.read_text()) / 1000.0
            break
        except (OSError, ValueError):
            continue
    lines.append(f"thermal   {temp:.1f} C" if temp is not None else "thermal   not exposed")
    api.progress(70, "network")
    lines.append("")
    lines.append("# addresses")
    result = api.run(["ip", "-o", "addr", "show", "scope", "global"], timeout=3)
    lines.extend(result.stdout.splitlines() or ["no global addresses"])
    text = "\n".join(lines) + "\n"
    target = api.write_text("system-report.txt", text)
    api.log(f"report saved to {target}")
    for line in lines:
        api.log(line)
    api.progress(100, "done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
