"""APRS / AX.25 encoding and decoding."""

from __future__ import annotations

import pytest

from cinder.hardware import aprs


def test_ax25_round_trip():
    info = aprs.encode_position(40.1, -75.2, comment="CINDER",
                                altitude_m=12.0)
    frame = aprs.encode_frame("N0CALL-7", info, path=["WIDE1-1"])
    decoded = aprs.decode_frame(frame)
    assert decoded.source == "N0CALL-7"
    assert decoded.destination == "APRS"
    assert decoded.path == ["WIDE1-1"]
    assert decoded.control == 0x03
    assert decoded.pid == 0xF0
    assert decoded.text.startswith("!4006.00N/07512.00W>")


def test_position_round_trip():
    info = aprs.encode_position(-33.86, 151.21, comment="SYDNEY",
                                altitude_m=58.0)
    position = aprs.decode_position(info)
    assert position is not None
    assert position.lat == pytest.approx(-33.86, abs=0.001)
    assert position.lon == pytest.approx(151.21, abs=0.001)
    assert position.symbol == ">"
    assert "SYDNEY" in position.comment
    assert position.altitude_m == pytest.approx(58.0, abs=1.0)


def test_address_extension_bits():
    dest = aprs.encode_address("APRS", 0, last=False, command=True)
    src = aprs.encode_address("N0CALL", 7, last=True)
    assert dest[-1] & 0x01 == 0
    assert dest[-1] & 0x80 == 0x80
    assert src[-1] & 0x01 == 1
    assert (src[-1] >> 1) & 0x0F == 7


def test_invalid_callsigns():
    with pytest.raises(aprs.AprsError):
        aprs.encode_address("", 0)
    with pytest.raises(aprs.AprsError):
        aprs.encode_address("TOOLONGCALL", 0)
    with pytest.raises(aprs.AprsError):
        aprs.encode_address("N0CALL", 16)
    with pytest.raises(aprs.AprsError):
        aprs.decode_frame(b"short")


def test_decode_position_rejects_text():
    assert aprs.decode_position("hello") is None
    assert aprs.decode_position("CINDER|N0CALL|hi") is None


def test_no_path_sets_only_source_extension():
    frame = aprs.encode_frame("K1ABC-7", "!4006.00N/07512.00W>CINDER")
    dest = frame[0:7]
    src = frame[7:14]
    assert dest[-1] & 0x01 == 0
    assert src[-1] & 0x01 == 1
    decoded = aprs.decode_frame(frame)
    assert decoded.source == "K1ABC-7"
    assert decoded.path == []
