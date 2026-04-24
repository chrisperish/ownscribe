"""TUI audio level meter for the recording loop.

Renders 1-2 horizontal bars (mic / system) with smooth peak-hold decay,
then redraws them in place each tick using ANSI cursor controls.
"""

from __future__ import annotations

import math
import os
import sys
import time

DB_FLOOR = -60.0
DB_CEIL = 0.0
# 9 chars: index 0 = empty, 1..7 = partial 8th-blocks, 8 = full block.
BLOCKS = " ▏▎▍▌▋▊▉█"

# Peak-hold half-life when decaying (seconds). Attack is instantaneous.
_DECAY_HALF_LIFE = 0.4

# Region thresholds (dB).
_YELLOW_DB = -18.0
_RED_DB = -6.0

_GREEN = "\x1b[32m"
_YELLOW = "\x1b[33m"
_RED = "\x1b[31m"
_RESET = "\x1b[0m"


def _peak_to_db(peak: float) -> float:
    db = 20.0 * math.log10(max(peak, 1e-6))
    if db < DB_FLOOR:
        return DB_FLOOR
    if db > DB_CEIL:
        return DB_CEIL
    return db


def _cell_color(cell_index: int, width: int, use_color: bool) -> str:
    if not use_color:
        return ""
    right_db = DB_FLOOR + (cell_index + 1) * (DB_CEIL - DB_FLOOR) / width
    if right_db <= _YELLOW_DB:
        return _GREEN
    if right_db <= _RED_DB:
        return _YELLOW
    return _RED


def _render_bar(peak: float, width: int, use_color: bool) -> tuple[str, float]:
    db = _peak_to_db(peak)
    frac = (db - DB_FLOOR) / (DB_CEIL - DB_FLOOR)
    eighths = int(round(frac * width * 8))
    full_cells = eighths // 8
    partial = eighths % 8

    parts: list[str] = []
    last_color = ""
    for c in range(full_cells):
        color = _cell_color(c, width, use_color)
        if color != last_color:
            parts.append(color)
            last_color = color
        parts.append(BLOCKS[8])

    used = full_cells
    if partial > 0 and full_cells < width:
        color = _cell_color(full_cells, width, use_color)
        if color != last_color:
            parts.append(color)
            last_color = color
        parts.append(BLOCKS[partial])
        used += 1

    if use_color and last_color:
        parts.append(_RESET)
    if used < width:
        parts.append(" " * (width - used))

    return "".join(parts), db


class MeterRenderer:
    def __init__(
        self,
        width: int = 30,
        show_mic: bool = True,
        show_system: bool = True,
    ) -> None:
        self.width = width
        self.show_mic = show_mic
        self.show_system = show_system
        self._smoothed: dict[str, float] = {"mic": 0.0, "sys": 0.0}
        self._last_t: float | None = None
        self._lines_drawn: int = 0
        self._use_color: bool = "NO_COLOR" not in os.environ

    def _smooth(self, key: str, raw: float, dt: float) -> float:
        cur = self._smoothed[key]
        if raw >= cur:
            cur = raw
        else:
            decay = 0.5 ** (dt / _DECAY_HALF_LIFE)
            cur = max(raw, cur * decay)
        self._smoothed[key] = cur
        return cur

    def render(
        self,
        *,
        mic: float | None = None,
        system: float | None = None,
        status: str = "",
    ) -> str:
        now = time.monotonic()
        dt = 0.0 if self._last_t is None else max(0.0, now - self._last_t)
        self._last_t = now

        lines: list[str] = []
        if self.show_system:
            raw = 0.0 if system is None else max(0.0, system)
            level = self._smooth("sys", raw, dt)
            bar, db = _render_bar(level, self.width, self._use_color)
            lines.append(f" Sys  [{bar}] {db:>5.1f} dB")
        if self.show_mic:
            raw = 0.0 if mic is None else max(0.0, mic)
            level = self._smooth("mic", raw, dt)
            bar, db = _render_bar(level, self.width, self._use_color)
            lines.append(f" Mic  [{bar}] {db:>5.1f} dB")
        if status:
            lines.append(f" {status}")
        return "\n".join(lines)

    def draw(
        self,
        *,
        mic: float | None = None,
        system: float | None = None,
        status: str = "",
    ) -> None:
        block = self.render(mic=mic, system=system, status=status)
        new_lines = block.split("\n")
        out = sys.stdout
        if self._lines_drawn:
            out.write(f"\x1b[{self._lines_drawn}F")
        for line in new_lines:
            out.write("\x1b[2K" + line + "\n")
        self._lines_drawn = len(new_lines)
        out.flush()

    def teardown(self) -> None:
        if self._lines_drawn:
            sys.stdout.write("\n")
            sys.stdout.flush()
        self._lines_drawn = 0
