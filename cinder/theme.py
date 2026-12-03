"""Visual language for CINDER.

Charcoal, soot and restrained acid-teal.  The palette is deliberately small:
the panel is a 320x170 ST7789, so contrast and spacing do more work than colour.
Type is deliberately larger than the first cut: this panel is viewed at arm's
length in daylight, not on a desk.
"""

from __future__ import annotations

from dataclasses import dataclass

WIDTH = 320
HEIGHT = 170

# Core palette -- lifted contrast for the ST7789's limited, slightly washed gamut.
BLACK = (5, 6, 8)
BG = (13, 15, 18)
PANEL = (21, 25, 29)
PANEL_HI = (33, 39, 45)
LINE = (58, 68, 75)
LINE_SOFT = (37, 44, 50)
TEXT = (238, 242, 238)
TEXT_DIM = (170, 181, 173)
TEXT_FAINT = (122, 134, 126)
ACCENT = (62, 224, 194)          # bright teal
ACCENT_DIM = (30, 109, 98)
ACID = (176, 226, 92)            # used only for "ready" / active TX
AMBER = (232, 178, 84)
RED = (232, 100, 90)
BLUE = (108, 172, 224)

#: Defaults used by themes and palette switching.
DEFAULT_PALETTE = {
    "BLACK": BLACK,
    "BG": BG,
    "PANEL": PANEL,
    "PANEL_HI": PANEL_HI,
    "LINE": LINE,
    "LINE_SOFT": LINE_SOFT,
    "TEXT": TEXT,
    "TEXT_DIM": TEXT_DIM,
    "TEXT_FAINT": TEXT_FAINT,
    "ACCENT": ACCENT,
    "ACCENT_DIM": ACCENT_DIM,
    "ACID": ACID,
    "AMBER": AMBER,
    "RED": RED,
    "BLUE": BLUE,
}


def reset_palette() -> None:
    """Restore the built-in Cinder palette."""
    globals().update(DEFAULT_PALETTE)


def apply_palette(palette: dict[str, tuple[int, int, int]]) -> None:
    """Apply named theme colours to the Cinder module globals."""
    reset_palette()
    for name, value in (palette or {}).items():
        key = str(name).upper()
        if (key in DEFAULT_PALETTE and isinstance(value, (tuple, list))
                and len(value) == 3):
            globals()[key] = tuple(int(v) for v in value)


# Layout metrics.  Prose and menus use DejaVu Sans; logs and editors use the
# matching mono face so columns and cursors stay aligned.
TOP_H = 20
BOTTOM_H = 17
CONTENT_TOP = TOP_H + 1
CONTENT_BOTTOM = HEIGHT - BOTTOM_H
PAD = 7
ROW_H = 19
BODY_FONT = 11
TITLE_FONT = 16
SMALL_FONT = 9
TEXT_FONT = 10
LINE_H = 13
HEADER_RULE_Y = CONTENT_TOP + 28
BODY_TOP = CONTENT_TOP + 32
PANEL_TITLE_H = 20


def status_colour(status: str) -> tuple[int, int, int]:
    return {
        "verified": ACID,
        "ready": ACID,
        "available": ACCENT,
        "unverified": AMBER,
        "degraded": AMBER,
        "current": ACCENT,
        "unavailable": TEXT_FAINT,
        "error": RED,
        "denied": RED,
    }.get(status, TEXT_DIM)


@dataclass(frozen=True)
class Glyph:
    """Tiny geometric icons drawn with primitives (no image assets)."""

    name: str
