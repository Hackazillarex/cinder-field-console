"""Key mapping and simulator tests."""

from __future__ import annotations

from cinder.input.keys import char_for, key_name
from cinder.input.sim_source import SimInput


def test_key_names():
    assert key_name(1) == "esc"
    assert key_name(28) == "enter"
    assert key_name(103) == "up"
    assert key_name(138) == "help"
    assert key_name(389) == "fn"


def test_shift_characters():
    assert char_for("a", False) == "a"
    assert char_for("a", True) == "A"
    assert char_for("1", True) == "!"
    assert char_for("slash", True) == "?"
    assert char_for("enter", False) == ""


def test_simulator_feeds_text_and_named_keys():
    sim = SimInput()
    sim.feed_text("ab")
    sim.feed_name("enter")
    events = sim.poll(0.05)
    assert [e.key for e in events] == ["a", "b", "enter"]
    assert events[0].ch == "a"


def test_simulator_shift_text():
    sim = SimInput()
    sim.feed_text("A!")
    events = sim.poll(0.05)
    assert [e.ch for e in events] == ["A", "!"]
    assert events[0].shift
