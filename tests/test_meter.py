"""Tests for the TUI sound-meter renderer."""

from __future__ import annotations

import os
from unittest import mock

import pytest

from ownscribe.audio.meter import (
    DB_FLOOR,
    MeterRenderer,
    _peak_to_db,
    _render_bar,
)


def test_peak_to_db_floor_and_ceil():
    assert _peak_to_db(0.0) == pytest.approx(DB_FLOOR)
    assert _peak_to_db(1.0) == pytest.approx(0.0)
    assert _peak_to_db(2.0) == pytest.approx(0.0)


def test_render_bar_silent_is_empty():
    bar, db = _render_bar(0.0, width=30, use_color=False)
    assert db == pytest.approx(DB_FLOOR)
    # No filled blocks of any size; only spaces.
    assert bar.strip("") == " " * 30


def test_render_bar_full_is_solid():
    bar, db = _render_bar(1.0, width=30, use_color=False)
    assert db == pytest.approx(0.0)
    assert bar == "█" * 30


def test_render_no_color_when_no_color_env_set(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    r = MeterRenderer(width=30, show_mic=True, show_system=True)
    out = r.render(mic=0.5, system=0.5, status="Recording: 00:01")
    assert "\x1b[3" not in out  # no color escapes (\x1b[31/32/33)


def test_smoothing_decays_not_jumps():
    r = MeterRenderer(width=30, show_mic=True, show_system=False)
    # First call: instant attack to 1.0
    r._smooth("mic", 1.0, dt=0.01)
    # Next call: input drops to 0.0; smoothed value must not snap to 0
    decayed = r._smooth("mic", 0.0, dt=0.01)
    assert decayed > 0.0
    assert decayed < 1.0


def test_show_system_false_renders_one_bar_plus_status():
    r = MeterRenderer(width=10, show_mic=True, show_system=False)
    out = r.render(mic=0.1, status="Recording: 00:05")
    lines = out.split("\n")
    assert len(lines) == 2  # one bar + status
    assert "Mic" in lines[0]
    assert "Sys" not in out
    assert "Recording: 00:05" in lines[1]


def test_show_mic_false_renders_one_bar_plus_status():
    r = MeterRenderer(width=10, show_mic=False, show_system=True)
    out = r.render(system=0.1, status="Recording: 00:05")
    lines = out.split("\n")
    assert len(lines) == 2
    assert "Sys" in lines[0]
    assert "Mic" not in out


def test_draw_uses_cursor_up_after_first_frame():
    r = MeterRenderer(width=10, show_mic=True, show_system=True)
    with mock.patch("ownscribe.audio.meter.sys.stdout") as fake_out:
        r.draw(mic=0.5, system=0.5, status="ok")
        first_writes = "".join(call.args[0] for call in fake_out.write.call_args_list)
        # First frame: no cursor-up sequence
        assert "\x1b[3F" not in first_writes
        fake_out.reset_mock()
        r.draw(mic=0.5, system=0.5, status="ok")
        second_writes = "".join(call.args[0] for call in fake_out.write.call_args_list)
        # Second frame: 3 lines (sys + mic + status) so we move up 3.
        assert "\x1b[3F" in second_writes


def test_teardown_emits_newline_when_drawn():
    r = MeterRenderer(width=10, show_mic=True, show_system=False)
    with mock.patch("ownscribe.audio.meter.sys.stdout") as fake_out:
        r.draw(mic=0.5, status="ok")
        fake_out.reset_mock()
        r.teardown()
        writes = "".join(call.args[0] for call in fake_out.write.call_args_list)
        assert writes == "\n"
