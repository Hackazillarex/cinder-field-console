"""Font loading and text measurement."""

from __future__ import annotations

from pathlib import Path

from PIL import ImageFont

from ..config import Paths

#: UI text is proportional; logs, source and editors stay monospaced.
FACES = {
    (False, False): "DejaVuSans.ttf",
    (True, False): "DejaVuSans-Bold.ttf",
    (False, True): "DejaVuSansMono.ttf",
    (True, True): "DejaVuSansMono-Bold.ttf",
}


class FontBook:
    def __init__(self, app_root: Path | None = None):
        root = (app_root or Paths.resolve().app) / "assets" / "fonts"
        self._dir = root
        self._cache: dict[tuple[bool, bool, int], ImageFont.FreeTypeFont] = {}
        self._fallback: dict[int, ImageFont.ImageFont] = {}

    def get(self, size: int, bold: bool = False, mono: bool = False
            ) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        key = (bool(bold), bool(mono), size)
        if key in self._cache:
            return self._cache[key]
        path = self._dir / FACES[(bool(bold), bool(mono))]
        try:
            font = ImageFont.truetype(str(path), size=size)
        except OSError:
            # Pull the proportional face first, then mono, before the bitmap
            # fallback.  A missing asset must not make the console unreadable.
            for alt in ((True, False), (False, True)):
                alt_path = self._dir / FACES[(bool(bold), alt[1])]
                try:
                    font = ImageFont.truetype(str(alt_path), size=size)
                    break
                except OSError:
                    continue
            else:
                if size not in self._fallback:
                    self._fallback[size] = ImageFont.load_default(size=size)
                return self._fallback[size]
        self._cache[key] = font
        return font

    def measure(self, text: str, size: int, bold: bool = False,
                mono: bool = False) -> tuple[int, int]:
        font = self.get(size, bold, mono)
        box = font.getbbox(text)
        return box[2] - box[0], box[3] - box[1]

    def advance(self, size: int, bold: bool = False, mono: bool = False) -> int:
        font = self.get(size, bold, mono)
        try:
            return int(round(font.getlength("M")))
        except AttributeError:
            return size // 2 + 1
