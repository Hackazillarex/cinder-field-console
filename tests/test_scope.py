"""Scope policy tests -- no network access required."""

from __future__ import annotations


from cinder.safety import ScopeGuard


def test_ip_inside_allowlist():
    guard = ScopeGuard(True, ["10.0.0.0/8", "192.168.0.0/16"])
    assert guard.check("10.1.2.3").allowed
    assert guard.check("192.168.50.9").allowed


def test_ip_outside_allowlist():
    guard = ScopeGuard(True, ["10.0.0.0/8"])
    decision = guard.check("203.0.113.5")
    assert not decision.allowed
    assert "outside" in decision.reason


def test_empty_and_invalid_targets():
    guard = ScopeGuard(True, ["10.0.0.0/8"])
    assert not guard.check("").allowed
    assert not guard.check("not a host!").allowed


def test_disabled_scope_blocks_everything():
    guard = ScopeGuard(False, ["10.0.0.0/8"])
    assert not guard.check("10.1.2.3").allowed


def test_explicit_host_allow(tmp_path):
    guard = ScopeGuard(True, ["device.local"])
    # Explicit host entries are matched before resolution.
    assert guard.check("device.local").allowed
    assert guard.check("DEVICE.LOCAL").allowed
