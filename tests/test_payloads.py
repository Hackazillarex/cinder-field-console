"""Payload store, manifest and import tests."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from cinder.config import Paths
from cinder.payloads.store import ID_RE, PayloadStore

ROOT = Path(__file__).resolve().parent.parent


def make_paths(tmp_path: Path) -> Paths:
    data = tmp_path / "data"
    logs = tmp_path / "logs"
    return Paths(
        app=ROOT,
        payloads_builtin=ROOT / "payloads",
        data=data,
        payloads_user=data / "payloads",
        logs=logs,
        cache=data / "cache",
        settings=data / "settings.json",
        scope=data / "scope.json",
    )


def test_builtins_scan_and_validate(tmp_path):
    store = PayloadStore(make_paths(tmp_path))
    payloads = store.scan()
    ids = {p.id for p in payloads}
    assert {"system-report", "payload-selftest", "wifi-inventory"} <= ids
    for payload in payloads:
        assert not payload.manifest_error, payload.id
        assert not payload.error, payload.id
        assert payload.risk in ("passive", "active")


def test_create_and_delete(tmp_path):
    store = PayloadStore(make_paths(tmp_path))
    payload, slug = store.create("My Test Payload")
    assert payload is not None
    assert slug == "my-test-payload"
    assert ID_RE.match(payload.id)
    assert (payload.path / "manifest.json").exists()
    ok, message = store.delete(payload)
    assert ok, message
    assert not payload.path.exists()


def test_duplicate_create_is_rejected(tmp_path):
    store = PayloadStore(make_paths(tmp_path))
    store.create("Twice")
    payload, message = store.create("Twice")
    assert payload is None
    assert "already exists" in message


def test_builtin_is_read_only(tmp_path):
    store = PayloadStore(make_paths(tmp_path))
    builtin = next(p for p in store.scan() if p.builtin)
    assert store.save_source(builtin, "x") is False
    assert store.save_manifest(builtin, {})[0] is False
    assert store.delete(builtin)[0] is False


def test_import_zip_rejects_unsafe_path(tmp_path):
    src = tmp_path / "evil.zip"
    with zipfile.ZipFile(src, "w") as zf:
        zf.writestr("evil/manifest.json", json.dumps({
            "id": "evil", "name": "Evil", "version": "1.0.0",
            "description": "x", "risk": "passive",
        }))
        zf.writestr("evil/../../etc/passwd", "nope")
    store = PayloadStore(make_paths(tmp_path))
    ok, message = store.import_path(str(src))
    assert not ok
    assert not (tmp_path / "data" / "payloads" / "evil").exists()


def test_import_valid_directory(tmp_path):
    src = tmp_path / "good"
    src.mkdir()
    (src / "manifest.json").write_text(json.dumps({
        "id": "good", "name": "Good", "version": "1.0.0",
        "description": "ok", "risk": "passive",
    }), encoding="utf-8")
    (src / "main.py").write_text("print('ok')\n", encoding="utf-8")
    store = PayloadStore(make_paths(tmp_path))
    ok, message = store.import_path(str(src))
    assert ok, message
    assert (tmp_path / "data" / "payloads" / "good" / "main.py").exists()
