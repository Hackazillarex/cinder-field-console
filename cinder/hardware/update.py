"""Over-the-air update client.

CINDER updates itself from a small, self-hosted release feed: a JSON manifest
plus a source tarball and its SHA-256.  The client only ever *checks*, then
*downloads and verifies*, then *applies* — and only the first of those is
passive.  Nothing runs automatically: the operator confirms each step, the
download is checksum-verified before extraction, and the previous install is
backed up so a failed update can be rolled back.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
import time
from pathlib import Path
from urllib import request

from ..version import __version__

MANIFEST_NAME = "version.json"


def _version_key(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in str(version).split("."):
        digits = "".join(c for c in chunk if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def _fetch_json(url: str, timeout: float = 10.0) -> dict:
    with request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def manifest_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/" + MANIFEST_NAME


def check(base_url: str, timeout: float = 10.0) -> dict:
    """Fetch and validate the release manifest.

    Returns the manifest dict, or raises ``ValueError``/``URLError``.
    """
    manifest = _fetch_json(manifest_url(base_url), timeout)
    for field in ("version", "artifact", "sha256"):
        if field not in manifest or not manifest[field]:
            raise ValueError(f"update manifest missing field {field!r}")
    return manifest


def newer(manifest_version: str, current: str = __version__) -> bool:
    return _version_key(manifest_version) > _version_key(current)


def verify_sha256(path: Path, expected: str) -> bool:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().lower() == str(expected).strip().lower()


def download(base_url: str, artifact: str, sha256: str, dest_dir: Path,
             timeout: float = 180.0) -> Path:
    """Download the artifact to ``dest_dir`` and verify its checksum."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Only allow a plain filename, never a path, in the manifest.
    name = Path(artifact).name
    if not name or name != artifact:
        raise ValueError(f"invalid artifact name {artifact!r}")
    target = dest_dir / name
    tmp = target.with_suffix(target.suffix + ".part")
    url = base_url.rstrip("/") + "/" + artifact
    with request.urlopen(url, timeout=timeout) as resp, open(tmp, "wb") as fh:
        shutil.copyfileobj(resp, fh)
    if not verify_sha256(tmp, sha256):
        tmp.unlink(missing_ok=True)
        raise ValueError("checksum mismatch; downloaded file was rejected")
    tmp.replace(target)
    return target


def _safe_members(tar: tarfile.TarFile, root: Path) -> None:
    """Reject any archive member that would escape ``root``."""
    root_resolved = root.resolve()
    for member in tar.getmembers():
        dest = (root / member.name).resolve()
        if not (dest == root_resolved or root_resolved in dest.parents):
            raise ValueError(f"archive member escapes target: {member.name!r}")


def apply(tarball: Path, root: Path) -> Path:
    """Back up ``root`` and extract the verified tarball over it.

    Returns the backup directory so a failed update can be restored.
    """
    if not root.is_dir():
        raise ValueError(f"install root missing: {root}")
    backup = root.parent / f"cinder-backup-{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.copytree(root, backup, symlinks=True)
    try:
        with tarfile.open(tarball, "r:*") as tar:
            _safe_members(tar, root)
            tar.extractall(root)
    except Exception:
        # Restore the previous install before propagating the failure.
        _restore(backup, root)
        raise
    return backup


def _restore(backup: Path, root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    shutil.move(str(backup), str(root))
