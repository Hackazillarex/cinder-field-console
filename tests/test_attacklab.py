"""Wi-Fi Attack Lab helpers, tool gates and screen tests."""

from __future__ import annotations

from types import SimpleNamespace

from cinder.hardware import attacklab, scalpel


class Job:
    def __init__(self):
        self.lines = []

    def log(self, line):
        self.lines.append(str(line))


def test_channel_argument_and_availability():
    assert attacklab._channel_arg("6") == "6a"
    assert attacklab._channel_arg("36") == "36b"
    assert attacklab._channel_arg("nope") == ""
    status = attacklab.available()
    for key in ("monitor", "deauth", "pmkid", "beacon", "wps_scan", "wps",
                "rogue"):
        assert key in status
    assert attacklab.capability()[0] in ("unavailable", "degraded", "unverified")


def test_invalid_targets_are_rejected(tmp_path):
    paths = SimpleNamespace(data=tmp_path)
    bad = scalpel.Target("bad", "nope", "6", "WPA2")
    job = Job()
    assert attacklab.deauth(bad, "", 4, job) is False
    assert attacklab.pmkid(paths, bad, 20, job) is None
    assert job.lines


def test_attack_lab_screens_construct(tmp_path):
    from cinder.app import App
    from cinder.screens.attacklab import (AttackLabScreen,
                                          AttackTargetScreen,
                                          AttackTargetsScreen)
    from cinder.screens.home import MODULES
    from cinder.screens.rfops import RFOpsScreen
    from cinder.screens.wifi import WifiScreen

    assert any(row[0] == "rfops" for row in MODULES)
    app = App(sim=True, data_dir=tmp_path / "data")
    try:
        lab = AttackLabScreen(app)
        app.push(lab)
        app.draw()
        assert any(item.label == "Choose target" for item in lab.all_items)
        targets = AttackTargetsScreen(app)
        app.push(targets)
        app.draw()
        assert targets.all_items
        target = AttackTargetScreen(app, scalpel.sim_targets()[0])
        app.push(target)
        app.draw()
        assert any(item.label == "PMKID capture" for item in target.all_items)
        app.pop()
        app.pop()
        wifi = WifiScreen(app)
        app.push(wifi)
        app.draw()
        assert any(item.label == "Wi-Fi Attack Lab" for item in wifi.all_items)
        app.pop()
        ops = RFOpsScreen(app)
        app.push(ops)
        app.draw()
        assert not any(item.label == "Wi-Fi Attack Lab" for item in ops.all_items)
    finally:
        app.shutdown()


def test_attack_lab_lines(tmp_path):
    lines = attacklab.lines(SimpleNamespace(data=tmp_path))
    assert lines[0] == "# Wi-Fi attack lab"
    assert any("Phase 1" in line for line in lines)


def test_targets_from_live_recon():
    from types import SimpleNamespace as NS

    ap = NS(bssid="02:11:22:33:44:55", ssid="LIVE-LAB", channel="6",
            security="WPA2", dbm=-45, clients={"aa:bb:cc:dd:ee:ff"})
    scanner = NS(running=True, snapshot=lambda: {"aps": [ap]})
    rows = attacklab.targets(scanner)
    assert any(row.bssid == "02:11:22:33:44:55" and row.ssid == "LIVE-LAB"
               and row.clients == 1 for row in rows)
