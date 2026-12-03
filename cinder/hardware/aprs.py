"""Small APRS / AX.25 codec used by the LoRa module.

APRS position reports are sent as AX.25 UI frames.  The Cap LoRa-1262 is an
868-923 MHz SX1262, so only the regional APRS frequencies that fit that range
are exposed by :mod:`cinder.hardware.lora`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class AprsError(ValueError):
    pass


def _callsign(value: str) -> tuple[str, int]:
    text = (value or "").strip().upper()
    if "-" in text:
        base, _, suffix = text.partition("-")
        try:
            ssid = int(suffix or 0)
        except ValueError as exc:
            raise AprsError(f"invalid SSID in {value!r}") from exc
    else:
        base, ssid = text, 0
    base = base.strip()
    if not base or len(base) > 6 or not all(ch.isalnum() for ch in base):
        raise AprsError(f"invalid callsign {value!r}")
    if not 0 <= ssid <= 15:
        raise AprsError("SSID must be 0..15")
    return base, ssid


def encode_address(call: str, ssid: int = 0, *, last: bool = False,
                   command: bool = False) -> bytes:
    base, parsed = _callsign(f"{call}-{ssid}" if ssid else call)
    base = base.ljust(6)[:6]
    out = bytes((ord(ch) << 1) & 0xFE for ch in base)
    value = 0x60 | ((parsed & 0x0F) << 1)
    if command:
        value |= 0x80
    if last:
        value |= 0x01
    return out + bytes([value])


def encode_frame(source: str, info: bytes | str, *, destination: str = "APRS",
                 path: list[str] | tuple[str, ...] = ()) -> bytes:
    if isinstance(info, str):
        info = info.encode("utf-8", "replace")
    if len(info) > 255:
        raise AprsError("APRS info field is too long")
    dest_call = destination.split("-")[0]
    source_call = source.split("-")[0]
    source_ssid = _callsign(source)[1]
    dest_ssid = _callsign(destination)[1]
    addresses = [encode_address(dest_call, dest_ssid, last=False,
                                command=True),
                 encode_address(source_call, source_ssid, last=not path)]
    for index, hop in enumerate(path):
        last = index == len(path) - 1
        call = hop.split("-")[0]
        ssid = _callsign(hop)[1] if "-" in hop else 0
        addresses.append(encode_address(call, ssid, last=last))
    return b"".join(addresses) + b"\x03\xf0" + info


def _decode_address(data: bytes, offset: int) -> tuple[str, int, bool, bool, int]:
    if offset + 7 > len(data):
        raise AprsError("short AX.25 address")
    chars = []
    for value in data[offset:offset + 6]:
        chars.append(chr(value >> 1))
    ssid_byte = data[offset + 6]
    call = "".join(chars).strip()
    ssid = (ssid_byte >> 1) & 0x0F
    last = bool(ssid_byte & 0x01)
    command = bool(ssid_byte & 0x80)
    return call, ssid, last, command, offset + 7


@dataclass
class Frame:
    destination: str
    source: str
    path: list[str] = field(default_factory=list)
    info: bytes = b""
    control: int = 0x03
    pid: int = 0xF0

    @property
    def text(self) -> str:
        return self.info.decode("utf-8", "replace")


def decode_frame(data: bytes) -> Frame:
    offset = 0
    addresses: list[tuple[str, int, bool, bool]] = []
    while True:
        call, ssid, last, command, offset = _decode_address(data, offset)
        addresses.append((call, ssid, last, command))
        if last:
            break
        if len(addresses) > 8:
            raise AprsError("too many AX.25 addresses")
    if len(addresses) < 2:
        raise AprsError("AX.25 frame needs destination and source")
    if offset + 2 > len(data):
        raise AprsError("missing AX.25 control/PID")
    control = data[offset]
    pid = data[offset + 1]
    info = data[offset + 2:]
    dest_call, dest_ssid = addresses[0][0], addresses[0][1]
    src_call, src_ssid = addresses[1][0], addresses[1][1]
    path = [f"{call}-{ssid}" if ssid else call for call, ssid, _, _ in addresses[2:]]
    return Frame(
        destination=dest_call if not dest_ssid else f"{dest_call}-{dest_ssid}",
        source=src_call if not src_ssid else f"{src_call}-{src_ssid}",
        path=path,
        info=info,
        control=control,
        pid=pid,
    )


def _position_lat(lat: float) -> str:
    hemi = "N" if lat >= 0 else "S"
    value = abs(lat)
    degrees = int(value)
    minutes = (value - degrees) * 60
    return f"{degrees:02d}{minutes:05.2f}{hemi}"


def _position_lon(lon: float) -> str:
    hemi = "E" if lon >= 0 else "W"
    value = abs(lon)
    degrees = int(value)
    minutes = (value - degrees) * 60
    return f"{degrees:03d}{minutes:05.2f}{hemi}"


def encode_position(lat: float, lon: float, *, comment: str = "CINDER",
                    altitude_m: float | None = None, symbol: str = ">",
                    messaging: bool = False) -> bytes:
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise AprsError("latitude/longitude out of range")
    table = "/"
    body = _position_lat(lat) + table + _position_lon(lon) + (symbol or ">")
    text = comment.strip() or "CINDER"
    if altitude_m is not None:
        feet = int(round(altitude_m * 3.28084))
        text += f" /A={feet:06d}"
    marker = "=" if messaging else "!"
    return (marker + body + text).encode("utf-8", "replace")


@dataclass
class Position:
    lat: float
    lon: float
    symbol: str = ">"
    comment: str = ""
    altitude_m: float | None = None


def decode_position(info: bytes | str) -> Position | None:
    text = info.decode("utf-8", "replace") if isinstance(info, bytes) else info
    if len(text) < 20 or text[0] not in "!=":
        return None
    try:
        lat_raw = text[1:9]
        lon_raw = text[10:19]
        lat_deg = int(lat_raw[0:2])
        lat_min = float(lat_raw[2:7])
        lon_deg = int(lon_raw[0:3])
        lon_min = float(lon_raw[3:8])
        lat = lat_deg + lat_min / 60
        lon = lon_deg + lon_min / 60
        if lat_raw[7] == "S":
            lat = -lat
        if lon_raw[8] == "W":
            lon = -lon
    except (ValueError, IndexError):
        return None
    comment = text[20:]
    altitude = None
    marker = " /A="
    if marker in comment:
        head, _, tail = comment.partition(marker)
        try:
            altitude = int(tail[:6]) / 3.28084
        except ValueError:
            altitude = None
        comment = head
    return Position(lat, lon, text[19], comment.strip(), altitude)
