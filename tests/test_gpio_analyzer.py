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


def test_parse_gpioinfo_v1_and_v2():
    v1 = (
        "gpiochip0 - 54 lines:\n"
        "\tline   0:      unnamed       unused   input  active-high\n"
        "\tline  17:      unnamed  \"gpio-ir-tx\"  output  active-high [used]\n"
        "\tline  27:      \"GPIO27\"       unused   input  active-high\n"
    )
    pins = gpio_analyzer.parse_gpioinfo(v1)
    assert [(pin.chip, pin.line) for pin in pins] == [
        ("gpiochip0", 0), ("gpiochip0", 17), ("gpiochip0", 27)]
    assert pins[0].readable
    assert not pins[1].readable
    assert "gpio-ir-tx" in pins[1].display
    assert pins[2].display == "GPIO27"

    v2 = (
        "gpiochip0 [pinctrl-bcm2835] (54 lines):\n"
        "  line   0: \"GPIO0\" input\n"
        "  line   1: \"GPIO1\" output\n"
    )
    pins = gpio_analyzer.parse_gpioinfo(v2)
    assert pins[0].readable
    assert not pins[1].readable


def test_logic_monitor_auto_constructs(tmp_path):
    from cinder.app import App
    from cinder.screens.gpio_analyzer import LogicMonitorScreen

    app = App(sim=True, data_dir=tmp_path)
    try:
        screen = LogicMonitorScreen(app)
        app.push(screen)
        app.draw()
        assert app.canvas.image.size == (320, 170)
        app.pop()
    finally:
        app.shutdown()


def test_pin_picker_lists_discovered_pins(tmp_path):
    from cinder.app import App
    from cinder.screens.gpio_analyzer import PinPickerScreen

    pin = gpio_analyzer.PinInfo("gpiochip0", 4, "GPIO4", "", "input")
    app = App(sim=True, data_dir=tmp_path)
    try:
        screen = PinPickerScreen(app)
        app.push(screen)
        screen.loading = False
        screen.job = None
        screen.on_loaded(([pin], ""))
        app.draw()
        assert app.canvas.image.size == (320, 170)
        assert screen.all_items[0].meta.get("pin") == pin
        app.pop()
    finally:
        app.shutdown()


def test_auto_pin_picks_the_most_active(monkeypatch):
    pins = [
        gpio_analyzer.PinInfo("gpiochip0", 4, "GPIO4", "", "input"),
        gpio_analyzer.PinInfo("gpiochip0", 27, "GPIO27", "", "input"),
    ]
    monkeypatch.setattr(gpio_analyzer, "list_pins", lambda: (pins, ""))
    samples = iter([[0, 0], [0, 1], [0, 0], [0, 1]])
    monkeypatch.setattr(
        gpio_analyzer, "read_lines",
        lambda _chip, _lines: dict(zip([4, 27], next(samples))))
    pin, error = gpio_analyzer.auto_pin(samples=4, interval=0)
    assert error == ""
    assert pin == pins[1]


def test_auto_pin_falls_back_to_a_real_pin_when_quiet(monkeypatch):
    pins = [gpio_analyzer.PinInfo("gpiochip0", 4, "GPIO4", "", "input")]
    monkeypatch.setattr(gpio_analyzer, "list_pins", lambda: (pins, ""))
    monkeypatch.setattr(
        gpio_analyzer, "read_lines",
        lambda _chip, _lines: {4: 0})
    pin, note = gpio_analyzer.auto_pin(samples=3, interval=0)
    assert pin == pins[0]
    assert note == "no activity"


def test_auto_pin_reports_no_readable_pins(monkeypatch):
    monkeypatch.setattr(gpio_analyzer, "list_pins",
                        lambda: ([], "no unused input pins"))
    pin, error = gpio_analyzer.auto_pin(samples=2, interval=0)
    assert pin is None
    assert error == "no unused input pins"
