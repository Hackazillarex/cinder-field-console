"""SMB Spy — discover SMB hosts on the local network.

Runs an nmap scan on port 445 to find hosts with SMB open, parses MAC
addresses and vendor info, and suggests next steps.

Ported from Hackazillarex's WiFi Pineapple Pager payload.
"""

from __future__ import annotations

import json
import os
import subprocess

import cinder_api as api


def get_network(iface: str) -> str:
    """Detect the CIDR for the given interface."""
    try:
        r = subprocess.run(
            f"ip -4 route show dev {iface} | awk '/scope link/ {{print $1}}'",
            shell=True, capture_output=True, text=True, timeout=5,
        )
        cidr = r.stdout.strip()
    except Exception:
        cidr = ""

    if not cidr:
        try:
            r = subprocess.run(
                f"ip -4 addr show {iface} | grep inet | awk '{{print $2}}'",
                shell=True, capture_output=True, text=True, timeout=5,
            )
            cidr = r.stdout.strip().split("\n")[0]
        except Exception:
            cidr = ""

    return cidr


def main() -> int:
    try:
        args = json.loads(os.environ.get("CINDER_ARGS", "{}"))
    except ValueError:
        args = {}

    iface = str(args.get("iface", "wlan0")).strip()

    if api.dry_run():
        api.log(f"dry-run: would scan port 445 on {iface} network")
        return 0

    try:
        api.require_active()
    except api.ActiveDenied as exc:
        api.log(f"!active denied: {exc}")
        return 3

    api.log(f"# SMB Spy v1.0 — by Hackazillarex")
    api.log(f"interface: {iface}")

    # Handle eth0 bring-up
    if iface == "eth0" and not os.path.exists(f"/sys/class/net/{iface}"):
        api.log(f"!{iface} not present")
        return 2

    cidr = get_network(iface)
    if not cidr:
        api.log(f"!no network detected on {iface}")
        return 2

    api.log(f"network: {cidr}")
    api.progress(20, "scanning port 445")

    # Nmap SMB scan
    result = api.run(["nmap", "-p", "445", "-n", cidr], timeout=120)

    if not result.ok:
        api.log(f"!nmap failed: {result.stderr[:300]}")
        return 5

    api.write_text("smb_nmap_raw.txt", result.stdout)

    # Parse results
    lines = result.stdout.split("\n")
    current_ip = ""
    smb_hosts = []
    report_lines = [
        "SMB Spy v1.0 — by Hackazillarex",
        f"Network: {cidr}",
        "=" * 40,
    ]

    for line in lines:
        if "Nmap scan report for" in line:
            current_ip = line.split()[-1]
        if "445/tcp open" in line and current_ip:
            mac = ""
            vendor = ""
            smb_hosts.append(current_ip)
            report_lines.append(f"")
            report_lines.append(f"SMB OPEN: {current_ip}")
        if "MAC Address" in line and current_ip in smb_hosts:
            parts = line.split()
            mac = parts[2] if len(parts) >= 3 else "unknown"
            vendor = ""
            if "(" in line and ")" in line:
                vendor = line.split("(")[1].split(")")[0]
            report_lines.append(f"  MAC: {mac}")
            report_lines.append(f"  Vendor: {vendor}")

    api.progress(80, "building report")

    # Next-step suggestions
    report_lines.append("")
    report_lines.append("=" * 40)
    report_lines.append("NEXT STEPS")
    report_lines.append("=" * 40)

    if not smb_hosts:
        report_lines.append("No SMB hosts found")
        api.log("no SMB hosts found")
    else:
        for ip in smb_hosts:
            report_lines.append(f"")
            report_lines.append(f"  Target: {ip}")
            report_lines.append(f"    smbclient -L //{ip} -U user")
            report_lines.append(f"    smbmap -H {ip} -u user -p pass")
            report_lines.append(f"    crackmapexec smb {ip}")

    report_lines.append("")
    report_lines.append(f"Found {len(smb_hosts)} SMB host(s)")

    report = "\n".join(report_lines) + "\n"
    api.write_text("smb_hosts.txt", report)
    api.log(report)
    api.log(f"+ found {len(smb_hosts)} SMB host(s)")

    api.progress(100, "done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
