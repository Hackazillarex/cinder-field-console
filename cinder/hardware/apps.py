"""Installed launcher applications for the Apps and Store modules."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class AppEntry:
    name: str
    exec: str
    categories: list[str]
    icon: str
    source: str
    desktop: str

    @property
    def category(self) -> str:
        return self.categories[0] if self.categories else "Other"

    @property
    def detail(self) -> str:
        return f"{self.category}  {self.source}"


def _roots() -> list[Path]:
    home = Path.home()
    return [
        Path("/usr/share/APPLaunch/applications"),
        Path("/usr/share/applications"),
        home / ".local/share/applications",
    ]


def _parse(path: Path) -> dict[str, str]:
    fields: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return fields
    for line in lines:
        if line.startswith("[") and line.strip() != "[Desktop Entry]":
            break
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key in ("Name", "Exec", "Icon", "Categories", "Type",
                   "NoDisplay", "Hidden", "Terminal"):
            fields.setdefault(key, value.strip())
    return fields


def installed_apps() -> list[AppEntry]:
    seen: set[str] = set()
    out: list[AppEntry] = []
    for root in _roots():
        if not root.exists():
            continue
        for path in sorted(root.glob("*.desktop")):
            fields = _parse(path)
            if fields.get("Type", "Application") != "Application":
                continue
            if fields.get("NoDisplay", "").lower() == "true":
                continue
            if fields.get("Hidden", "").lower() == "true":
                continue
            name = fields.get("Name", "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            categories = [c for c in fields.get("Categories", "").split(";") if c]
            out.append(AppEntry(
                name=name,
                exec=fields.get("Exec", ""),
                categories=categories,
                icon=fields.get("Icon", ""),
                source="APPLaunch" if "APPLaunch" in str(root) else (
                    "local" if root == Path.home() / ".local/share/applications"
                    else "system"),
                desktop=path.name,
            ))
    if any(app.source == "APPLaunch" for app in out):
        out = [app for app in out if app.source != "system"]
    out.sort(key=lambda app: (app.category.lower(), app.name.lower()))
    return out


def categories() -> list[str]:
    return sorted({app.category for app in installed_apps()})
