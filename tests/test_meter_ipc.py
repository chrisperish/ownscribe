"""Tests for the CoreAudioRecorder stdout meter parser."""

from __future__ import annotations

import io
from unittest import mock

from ownscribe.audio.coreaudio import CoreAudioRecorder


def _make_recorder(stdout_bytes: bytes) -> CoreAudioRecorder:
    with mock.patch("ownscribe.audio.coreaudio._find_binary", return_value=None):
        recorder = CoreAudioRecorder(mic=True)
    fake_proc = mock.MagicMock()
    fake_proc.stdout = io.BytesIO(stdout_bytes)
    recorder._process = fake_proc
    return recorder


def test_meter_lines_update_levels():
    recorder = _make_recorder(
        b"[METER] sys=0.123 mic=0.045\n[METER] sys=0.5 mic=0.5\n"
    )
    recorder._read_stdout()
    assert recorder.system_level == 0.5
    assert recorder.mic_level == 0.5


def test_mic_only_line_does_not_clobber_system():
    recorder = _make_recorder(
        b"[METER] sys=0.7 mic=0.3\n[METER] mic=0.9\n"
    )
    recorder._read_stdout()
    assert recorder.system_level == 0.7
    assert recorder.mic_level == 0.9


def test_garbage_lines_ignored():
    recorder = _make_recorder(
        b"hello world\n[SILENCE_WARNING] something\n[METER] sys=0.2 mic=0.1\nnot a meter\n"
    )
    recorder._read_stdout()
    assert recorder.system_level == 0.2
    assert recorder.mic_level == 0.1


def test_initial_levels_are_zero():
    recorder = _make_recorder(b"")
    assert recorder.mic_level == 0.0
    assert recorder.system_level == 0.0
    recorder._read_stdout()
    assert recorder.mic_level == 0.0
    assert recorder.system_level == 0.0


def test_has_mic_reflects_mic_flag():
    with mock.patch("ownscribe.audio.coreaudio._find_binary", return_value=None):
        with_mic = CoreAudioRecorder(mic=True)
        without_mic = CoreAudioRecorder(mic=False)
    assert with_mic.has_mic is True
    assert with_mic.has_system is True
    assert without_mic.has_mic is False
    assert without_mic.has_system is True
