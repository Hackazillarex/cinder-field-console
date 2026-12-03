"""WiGLE wardriving CSV/GPS/credentials and screen tests."""

from __future__ import annotations

from types import SimpleNamespace

from cinder.hardware import recon, wardrive


def test_auth_mode_and_frequency():
    assert "WPA2" in wardrive.auth_mode("WPA2")
    assert "WPA3" in wardrive.auth_mode("WPA3")
    assert "ESS" in wardrive.auth_mode("open")
    assert wardrive.frequency("6") == "2437"
    assert wardrive.frequency("36") == "5180"
    assert wardrive.frequency("6", 2437) == "2437"


def test_credentials_round_trip(tmp_path):
    paths = SimpleNamespace(data=tmp_path)
    target = wardrive.save_credentials(paths, "api-name", "api-token", True)
    assert target.exists()
    assert (target.stat().st_mode & 0o777) == 0o600
    data = wardrive.load_credentials(paths)
    assert data == {"name": "api-name", "token": "api-token", "donate": True}


def test_phone_gps_update():
    gps = wardrive.GpsReader()
    gps.phone_update(40.1, -75.2, 8)
    status = gps.status()
    assert "40.10000" in status
    assert "phone" in status


def test_csv_row_has_wigle_columns():
    ap = recon.AP(bssid="02:11:22:33:44:55", ssid="FIELD-LAB",
                  channel="6", frequency=2437, dbm=-42, security="WPA2")
    fix = wardrive.GpsFix(40.0, -75.0, 12.5, 4.0, "phone")
    row = wardrive._row(ap, fix)
    assert len(row) == 14
    assert row[0] == "02:11:22:33:44:55"
    assert row[1] == "FIELD-LAB"
    assert row[4] == "6"
    assert row[5] == "2437"
    assert row[6] == "-42"
    assert row[-1] == "WIFI"


def test_wardrive_screens_construct(tmp_path):
    from cinder.app import App
    from cinder.screens.home import HomeScreen
    from cinder.screens.wardrive import WardriveQRCodeScreen, WardriveScreen

    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        app.replace_root(HomeScreen(app))
        app.recon_scanner = recon.sim_scanner()
        screen = WardriveScreen(app)
        app.push(screen)
        app.draw()
        assert any(item.label == "Start wardriving" for item in screen.all_items)
        qr = WardriveQRCodeScreen(app, "Phone GPS",
                                  "https://192.168.1.2:8443/gps?token=x")
        app.push(qr)
        app.draw()
        app.pop()
    finally:
        app.shutdown()
