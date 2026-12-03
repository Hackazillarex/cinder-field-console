"""Global module search."""

from __future__ import annotations

from ..ui.widgets import MenuItem
from .base import ListScreen


class SearchScreen(ListScreen):
    title = "Search"
    breadcrumb = "Search"
    empty_text = "No matching module."

    def __init__(self, app):
        super().__init__(app)
        self.query = ""
        self._asked = False
        from .home import CATEGORY_LABELS, MODULES
        self.entries = MODULES
        self.category_labels = CATEGORY_LABELS

    def on_enter(self) -> None:
        if not self._asked:
            self._asked = True
            self.app.prompt("Search", "Module name or keyword", self.query, self._set_query)

    def _set_query(self, text: str) -> None:
        self.query = text
        needle = text.lower().strip()
        rows = []
        for key, label, icon, sub, category in self.entries:
            category_name = self.category_labels.get(category, category)
            haystack = f"{key} {label} {sub} {category_name}".lower()
            if not needle or needle in haystack:
                rows.append(MenuItem(label=label,
                                     detail=f"{sub} · {category_name.title()}",
                                     icon=icon, data=key))
        self.set_items(rows, keep=False)
        self.app.invalidate()

    def hints(self):
        return [("up/down", "Move"), ("enter", "Open"), ("/", "New search"), ("esc", "Back")]

    def on_key(self, event) -> bool:
        if event.key == "/":
            self.app.prompt("Search", "Module name or keyword", self.query, self._set_query)
            return True
        return super().on_key(event)

    def on_activate(self, item: MenuItem) -> None:
        from .home import _make_screen
        screen = _make_screen(self.app, str(item.data))
        if screen is not None:
            self.app.push(screen)
