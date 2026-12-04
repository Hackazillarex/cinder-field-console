"""Read-only GPIO monitor and I2C parser tests."""

from __future__ import annotations

import pytest

from cinder.hardware import gpio_analyzer


def test_pin_monitor_counts_edges_and_frequency():
    monitor = gpio_analyzer.PinMonitor(sim=True)
    for index, value in enumerate((0, 1, 0, 1, 0)):
        monitor.record(index * 0.1, value)
    status = monitor.status()
    assert status.value == 0
    assert status.transitions == 4
    assert status.samples == 5
    assert status.duty == 0.4
    assert status.hz == pytest.approx(10.0)


def test_pin_monitor_sim_start_stop():
    monitor = gpio_analyzer.PinMonitor(sim=True)
    ok, _why = monitor.start()
    assert ok
    assert monitor.running()
    monitor.stop()
    assert not monitor.running()


def test_pin_monitor_window_keeps_recent_samples():
    monitor = gpio_analyzer.PinMonitor(sim=True)
    for index in range(200):
        monitor.record(index * 0.01, index % 2)
    trace = monitor.trace(20, window=0.5)
    assert len(trace) == 20
    assert trace[-1][0] >= 1.9


def test_parse_i2cdetect_addresses_and_names():
    text = (
        "     0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f\n"
        "00:          -- -- -- -- -- -- -- -- -- -- -- -- --\n"
        "10: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --\n"
        "20: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --\n"
        "30: -- -- -- -- -- -- -- -- -- -- -- -- 3c -- -- --\n"
        "40: -- -- -- 43 -- -- -- -- -- -- -- -- -- -- -- --\n"
        "50: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --\n"
        "60: -- -- -- -- -- -- -- -- 68 -- -- -- -- -- -- --\n"
        "70: -- -- -- -- -- -- 76 -- -- -- -- -- -- -- -- --\n"
    )
    rows = gpio_analyzer.parse_i2cdetect(text)
    addresses = {address for address, _label in rows}
    assert addresses == {0x3C, 0x43, 0x68, 0x76}
    labels = dict(rows)
    assert "OLED" in labels[0x3C]
    assert "expander" in labels[0x43]
    assert "RTC" in labels[0x68]


def test_parse_i2cdetect_in_use_rows():
    text = ("     0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f\n"
            "30: -- -- -- -- -- -- -- -- -- -- -- -- UU -- -- --\n")
    rows = gpio_analyzer.parse_i2cdetect(text)
    assert rows == [(0x3C, "in use")]


def test_logic_monitor_screen_constructs(tmp_path):
    from cinder.app import App
    from cinder.screens.gpio_analyzer import LogicMonitorScreen

    app = App(sim=True, data_dir=tmp_path)
    try:
        screen = LogicMonitorScreen(app, "gpiochip0", 17)
        app.push(screen)
        app.draw()
        assert app.canvas.image.size == (320, 170)
        app.pop()
    finally:
        app.shutdown()
