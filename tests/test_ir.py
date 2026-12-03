"""IR universal-remote encoding, database and screen tests."""

from __future__ import annotations

from cinder.hardware import ir


def _reverse_byte(value: int) -> int:
    return int(f"{value:08b}"[::-1], 2)


def _decode_nec(frame: list[int]) -> list[int]:
    values = frame[2:-1]
    bits = []
    for index in range(0, len(values), 2):
        bits.append(1 if values[index + 1] > 1000 else 0)
    out = []
    for index in range(0, len(bits), 8):
        byte = sum(bits[index + bit] << bit for bit in range(8))
        out.append(_reverse_byte(byte))
    return out


def _assert_well_formed(frame: list[int]) -> None:
    assert len(frame) % 2 == 1
    assert all(value > 0 for value in frame)
    assert frame[0] > 1000
    assert frame[-1] > 0


def test_samsung_power_matches_known_necx2_code():
    frame = ir.encode_nec(7, 7, 2, True)
    _assert_well_formed(frame)
    assert _decode_nec(frame) == [0xE0, 0xE0, 0x40, 0xBF]


def test_lg_power_matches_known_nec1_code():
    frame = ir.encode_nec(4, -1, 8, False)
    _assert_well_formed(frame)
    assert _decode_nec(frame) == [0x20, 0xDF, 0x10, 0xEF]


def test_sony_and_jvc_frames_are_well_formed():
    for protocol in ("Sony12", "Sony15", "Sony20"):
        frame = ir.encode_sony(protocol, 1, 42, 21)
        _assert_well_formed(frame)
        assert len(frame) >= 27
    jvc = ir.encode_jvc(3, 8)
    _assert_well_formed(jvc)
    assert len(jvc) == 35


def test_rc5_frame_matches_kernel_encoder():
    # linux/drivers/media/rc/ir-rc5-decoder.c documents scancode 0x1e01
    # (system 30, command 1) as this raw sequence.
    expected = [889, 889, 1778, 1778, 889, 889, 889, 889, 889, 889,
                1778, 889, 889, 889, 889, 889, 889, 889, 889, 889,
                889, 1778, 889]
    frame = ir.encode_rc5(30, 1)
    assert frame == expected


def test_database_has_common_tv_brands():
    brands = ir.brands()
    assert "Samsung" in brands
    assert "LG" in brands
    assert "Sony" in brands
    assert "Philips" in brands
    assert "power" in ir.functions("Samsung")
    assert ir.remote_summary("Samsung").startswith("NECx2")
    entry = ir.remote("Samsung")
    frame, carrier, protocol = ir.encode(entry, "power")
    assert carrier == 38000
    assert protocol == "NECx2"
    _assert_well_formed(frame)


def test_remote_send_uses_direct_pulse(monkeypatch):
    captured = {}

    def fake_send(frame, carrier):
        captured["frame"] = frame
        captured["carrier"] = carrier

    monkeypatch.setattr(ir, "send_raw", fake_send)
    code = ir.remote_send("LG", "power")
    assert code == 0
    assert captured["carrier"] == 38000
    _assert_well_formed(captured["frame"])


def test_unknown_remote_is_reported():
    assert ir.remote_send("NoSuchBrand", "power") == 1
    assert ir.remote("NoSuchBrand") is None
    assert ir.functions("NoSuchBrand") == {}


def test_ir_screens_construct(tmp_path):
    from cinder.app import App
    from cinder.screens.home import HomeScreen
    from cinder.screens.ir import IRBrandScreen, IRRemoteScreen, IRScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.replace_root(HomeScreen(app))
        screen = IRScreen(app)
        app.push(screen)
        app.draw()
        assert any(item.label == "Universal remote" for item in screen.all_items)
        brands = IRBrandScreen(app)
        app.push(brands)
        app.draw()
        assert any(item.label == "Samsung" for item in brands.all_items)
        remote = IRRemoteScreen(app, "Samsung")
        app.push(remote)
        app.draw()
        assert any(item.label == "Power" for item in remote.all_items)
        app.pop()
        app.pop()
    finally:
        app.shutdown()
