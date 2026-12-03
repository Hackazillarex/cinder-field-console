#!/usr/bin/env python3
"""Build CINDER's compact IR remote database from an irdb checkout.

irdb (https://github.com/probonopd/irdb) stores each remote as a CSV of
protocol/device/subdevice/function rows.  CINDER only needs the common
television keys and a handful of protocols that can be encoded as raw pulse
trains for the CardputerZero gpio-ir-tx device.

Usage:
    tools/build-ir-db.py --irdb /path/to/irdb --out cinder/data/ir_remotes.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

CANONICAL = {
    "power": ("POWER", "POWER TOGGLE", "POWER ON", "POWER OFF", "KEY_POWER",
              "POWER ON/OFF"),
    "vol_up": ("VOLUME +", "VOL +", "VOLUME UP", "VOLUME+", "KEY_VOLUMEUP",
               "VOL UP", "VOL+"),
    "vol_down": ("VOLUME -", "VOL -", "VOLUME DOWN", "VOLUME-", "KEY_VOLUMEDOWN",
                 "VOL DOWN", "VOL-"),
    "ch_up": ("CHANNEL +", "CH +", "CHANNEL UP", "CHANNEL+", "KEY_CHANNELUP",
              "CH UP", "PR +", "PROGRAM +"),
    "ch_down": ("CHANNEL -", "CH -", "CHANNEL DOWN", "CHANNEL-",
                "KEY_CHANNELDOWN", "CH DOWN", "PR -", "PROGRAM -"),
    "mute": ("MUTE", "VOLUME MUTE", "KEY_MUTE"),
    "input": ("INPUT", "INPUT SOURCE", "SOURCE", "TV/VIDEO", "TV / VIDEO",
              "KEY_INPUT", "INPUT SELECT", "SOURCE SELECT"),
    "menu": ("MENU", "KEY_MENU", "MAIN MENU", "HOME", "SMART HUB", "SMART MENU"),
    "up": ("CURSOR UP", "UP", "KEY_UP", "ARROW UP", "CURSORUP"),
    "down": ("CURSOR DOWN", "DOWN", "KEY_DOWN", "ARROW DOWN", "CURSORDOWN"),
    "left": ("CURSOR LEFT", "LEFT", "KEY_LEFT", "ARROW LEFT", "CURSORLEFT"),
    "right": ("CURSOR RIGHT", "RIGHT", "KEY_RIGHT", "ARROW RIGHT", "CURSORRIGHT"),
    "ok": ("ENTER", "OK", "CURSOR OK", "CURSOR ENTER", "KEY_OK", "SELECT",
           "KEY_ENTER"),
    "back": ("RETURN", "BACK", "KEY_BACK", "LAST", "PREVIOUS CHANNEL",
             "PREV CH", "LAST CH"),
    "exit": ("EXIT", "KEY_EXIT", "EXIT/RETURN"),
    "guide": ("GUIDE", "EPG", "KEY_EPG", "TV GUIDE"),
    "info": ("INFO", "DISPLAY", "KEY_INFO", "STATUS"),
    "home": ("HOME", "SMART HUB", "MY APPS", "APPS"),
    "play": ("PLAY", "KEY_PLAY"),
    "pause": ("PAUSE", "KEY_PAUSE"),
    "stop": ("STOP", "KEY_STOP"),
    "rewind": ("REWIND", "REW", "KEY_REWIND"),
    "forward": ("FORWARD", "FF", "FFWD", "KEY_FORWARD"),
}
for _digit in range(10):
    CANONICAL[str(_digit)] = (str(_digit), f"KEY_{_digit}",
                              f"KEY {_digit}", f"DIGIT {_digit}")

SUPPORTED = {
    "NEC", "NEC1", "NEC2", "NECx1", "NECx2",
    "Sony12", "Sony15", "Sony20",
    "RC5", "JVC",
}

# Brands worth carrying even when a directory is noisy.  The generator also
# adds every brand with a supported TV remote, so this list only breaks ties.
PREFERRED = [
    "Samsung", "LG", "Sony", "Philips", "Toshiba", "Panasonic", "Vizio",
    "Sharp", "RCA", "Hitachi", "JVC", "Sanyo", "Mitsubishi", "Emerson",
    "TCL", "Hisense", "Insignia", "Westinghouse", "Element", "Sceptre",
    "Magnavox", "Sylvania", "Funai", "Daewoo", "Apex", "Polaroid",
    "Proscan", "Curtis", "Vestel", "Telefunken",
]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).upper()


def canonical_key(name: str) -> str | None:
    value = norm(name)
    for key, aliases in CANONICAL.items():
        if value in {norm(alias) for alias in aliases}:
            return key
    return None


def read_remote(path: Path) -> tuple[str, dict[str, tuple[str, int, int, int]]]:
    rows: dict[str, tuple[str, int, int, int]] = {}
    with path.open(newline="", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            protocol = (row.get("protocol") or "").strip()
            if protocol not in SUPPORTED:
                continue
            key = canonical_key(row.get("functionname") or "")
            if key is None:
                continue
            try:
                device = int(row.get("device") or 0)
                subdevice = int(row.get("subdevice") or -1)
                function = int(row.get("function") or 0)
            except ValueError:
                continue
            if key not in rows:
                rows[key] = (protocol, device, subdevice, function)
    return path.parent.name, rows


def score(rows: dict[str, tuple[str, int, int, int]]) -> tuple[int, int]:
    # Prefer remotes that have power, volume, channel and navigation, then
    # overall coverage.
    core = ("power", "vol_up", "vol_down", "ch_up", "ch_down", "mute",
            "input", "menu", "up", "down", "left", "right", "ok", "back")
    return (sum(1 for key in core if key in rows), len(rows))


def build(irdb: Path) -> dict:
    brands: dict[str, dict] = {}
    for path in sorted((irdb / "codes").glob("*/*/*.csv")):
        brand = path.parent.parent.name
        device_type = path.parent.name
        if "TV" not in device_type.upper() and "TELEVISION" not in device_type.upper():
            continue
        # Skip obviously odd directories such as "Unknown" unless they are the
        # only source for a brand.
        _, rows = read_remote(path)
        if not rows:
            continue
        if brand not in brands or score(rows) > score(brands[brand]["_rows"]):
            protocol, device, subdevice, _ = next(iter(rows.values()))
            brands[brand] = {
                "name": brand,
                "device": device_type,
                "protocol": protocol,
                "device_id": device,
                "subdevice": subdevice,
                "functions": {k: v[3] for k, v in rows.items()},
                "_rows": rows,
            }
    for entry in brands.values():
        entry.pop("_rows", None)
    ordered = {}
    for name in PREFERRED:
        if name in brands:
            ordered[name] = brands.pop(name)
    ordered.update(dict(sorted(brands.items())))
    return {
        "source": "irdb (https://github.com/probonopd/irdb)",
        "license": ("Contains/accesses irdb by Simon Peter and contributors, "
                    "used under permission. For licensing details and for "
                    "information on how to contribute to the database, see "
                    "https://github.com/probonopd/irdb"),
        "note": "Only NEC/NECx, Sony SIRC, RC5 and JVC remotes are included.",
        "brands": ordered,
    }


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--irdb", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=root / "cinder" / "data" / "ir_remotes.json")
    args = parser.parse_args()
    data = build(args.irdb)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
    print(f"wrote {args.out} ({len(data['brands'])} brands, "
          f"{args.out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
