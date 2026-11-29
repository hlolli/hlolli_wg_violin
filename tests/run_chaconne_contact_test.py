#!/usr/bin/env python3
"""Check physical contact through the opening bow change and chord roll."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_chaconne_sustain_test as common
from run_bow_test import harmonic_powers, period_metrics
import play_bach_chaconne as playback


ENTRY_LIMIT_DB = 1.5
BLOCK_SECONDS = 32 / common.RATE
CONTROL_LINE = re.compile(
    r"BACH_DOTTED_CONTACT\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+"
    r"([-+0-9.eE]+)\s+([-+0-9.eE]+)"
)


def verify_opening_pair(score: Path) -> None:
    notes = []
    for line in score.read_text(encoding="ascii").splitlines():
        if line.startswith('i "BachNote"'):
            fields = line.split()
            notes.append((float(fields[2]), float(fields[3]),
                          int(fields[4]), int(fields[5]), int(fields[17])))
    expected = ((0.0, 1.5, 69, 3, 0), (1.5, 0.5, 69, 3, 1))
    if len(notes) < 4 or (notes[2], notes[3]) != expected:
        raise ValueError("the opening dotted-note contact case changed")


def short_window(
    score: Path, performance: Path, end_bar: int = 2, start_bar: int = 1,
) -> tuple[str, tuple[float, float], tuple[float, float], tuple[float, float]]:
    bars, strokes = playback.parse_score(score)
    tempo = playback.parse_tempo(performance)
    start = playback.active_stroke(strokes, bars[start_bar]).start
    end = bars[end_bar]
    text = playback.render_performance(score, tempo, start, bars[start_bar])
    lines = []
    for line in text.splitlines():
        fields = line.split()
        if line.startswith('i "BachAudible"'):
            fields[3] = playback.format_number(end - start)
            line = " ".join(fields)
        elif line.startswith('i "'):
            if float(fields[2]) >= end - start - 1.0e-10:
                continue
        elif line.startswith("f 0 "):
            line = f"f 0 {playback.format_number(end - start)}"
        lines.append(line)
    origin = playback.seconds_at(start, tempo)

    def bounds(first: float, last: float) -> tuple[float, float]:
        return (playback.seconds_at(first, tempo) - origin,
                playback.seconds_at(last, tempo) - origin)

    return ("\n".join(lines) + "\n", bounds(1.25, 1.45),
            bounds(1.50, 1.60), bounds(1.80, 1.98))


def trace_score(source: Path, destination: Path, separate_strings: bool = False) -> None:
    text = re.sub(r'#include "([^"]+)"',
                  lambda match: f'#include "{(source.parent / match[1]).as_posix()}"',
                  source.read_text(encoding="utf-8"))
    voice = "  aLeft, aRight hlolli_wg_violin "
    if text.count(voice) != 1:
        raise ValueError("cannot locate the Chaconne string controller")
    trace = """  if iString == 3 && gkDottedShort[iString] != 0 then
    printks "BACH_DOTTED_CONTACT %.17g %.17g %.17g %.17g\\n", \\
        ksmps / sr, timeinsts(), kStrokeTrigger, kForce, kSpeed
  endif
"""
    if separate_strings:
        # Change the output mix while keeping bridge feedback between strings.
        replacements = (
            ("nchnls = 2", "nchnls = 4"),
            ("gaAudible init 0", "gaAudible init 0\ngaStems[] init 5"),
            ("  iDirectWeight =", "  gaStems[iString] = aRight\n  iDirectWeight ="),
            ("  outs gaAudible * tanh(aLeft * 0.90), \\\n"
             "      gaAudible * tanh(aRight * 0.90)",
             "  outq gaStems[1], gaStems[2], gaStems[3], gaStems[4]"),
        )
        for before, after in replacements:
            if text.count(before) != 1:
                raise ValueError("cannot separate the four Chaconne strings")
            text = text.replace(before, after)
    else:
        text = text.replace(voice, trace + voice)
    destination.write_text(text, encoding="utf-8")


def check_controls(log: str, start: float, end: float) -> None:
    rows = [tuple(map(float, match.groups()))
            for match in CONTROL_LINE.finditer(log)]
    rows = [row for row in rows
            if start + 3 * BLOCK_SECONDS <= row[0] <= end]
    if (not rows or rows[0][0] > start + 5 * BLOCK_SECONDS
            or rows[-1][0] < end - 2 * BLOCK_SECONDS
            or any(later[0] - earlier[0] > 1.5 * BLOCK_SECONDS
                   for earlier, later in zip(rows, rows[1:]))):
        raise ValueError("the dotted-short control trace is incomplete")
    if any(gate <= 0 or force <= 0 or speed == 0
           for _, gate, force, speed in rows):
        raise ValueError("the dotted short loses bow contact")
    for index, control in enumerate(("contact", "force", "speed"), 1):
        values = [row[index] for row in rows]
        if max(values) - min(values) > 1e-8:
            raise ValueError(f"the dotted short changes its commanded {control}")


def render_strings(options: argparse.Namespace, root: Path,
                   start_bar: int, end_bar: int) -> bytes:
    include = root / "roll.inc"
    text, _, _, _ = short_window(options.score, options.performance,
                                end_bar=end_bar, start_bar=start_bar)
    include.write_text(text, encoding="utf-8")
    csd = root / "roll.csd"
    trace_score(options.csd.resolve(), csd, separate_strings=True)
    output = root / "roll.wav"
    common.render(options.csound.resolve(), options.module.resolve(), csd,
                  include, output, ("BODY_LEVEL=0",))
    with wave.open(str(output), "rb") as stream:
        if (stream.getnchannels(), stream.getsampwidth(),
                stream.getframerate()) != (4, 3, common.RATE):
            raise ValueError("the roll render must contain four dry strings")
        return stream.readframes(stream.getnframes())


def string_samples(frames: bytes, string: int, start: float, end: float) -> list[int]:
    first = round(start * common.RATE)
    last = round(end * common.RATE)
    offset = 3 * (string - 1)
    return [int.from_bytes(frames[i:i + 3], "little", signed=True)
            for i in range(first * 12 + offset, last * 12 + offset, 12)]


def check_chord_rolls(options: argparse.Namespace, root: Path) -> None:
    frames = render_strings(options, root, 1, 8)
    tempo = playback.parse_tempo(options.performance)
    for label, string, midi, first, last in (
            ("rolled open E", 4, 76, 3.75, 4.35),
            ("rolled F4 on D", 2, 65, 6.46, 6.66),
            ("rolled D4 on G", 1, 62, 14.38, 14.69),
            ("rolled F5", 4, 77, 17.53, 17.95)):
        samples = string_samples(frames, string, playback.seconds_at(first, tempo),
                                 playback.seconds_at(last, tempo))
        check_octave(samples, label, 440.0 * 2.0 ** ((midi - 69) / 12.0))


def check_stopped_g_attack(options: argparse.Namespace, root: Path) -> None:
    frames = render_strings(options, root, 132, 143)
    tempo = playback.parse_tempo(options.performance)
    bars, strokes = playback.parse_score(options.score)
    origin = playback.seconds_at(playback.active_stroke(strokes, bars[132]).start, tempo)
    start = playback.seconds_at(bars[135], tempo) - origin
    samples = string_samples(frames, 1, start + 0.116, start + 0.376)
    pitch = 440.0 * 2.0 ** (-10.0 / 12.0)
    frame = round(0.04 * common.RATE)
    fundamental = 0.0
    upper = 0.0
    for first in range(0, len(samples) - frame + 1, frame // 4):
        powers = harmonic_powers(samples[first:first + frame], pitch, 16)
        fundamental += powers[0]
        upper += sum(powers[7:])
    if fundamental <= 0 or upper <= 0:
        raise ValueError("the bowed B3 attack is silent")
    ratio = 10.0 * math.log10(upper / fundamental)
    print(f"bar 135 B3, upper partials relative to fundamental {ratio:.2f} dB")
    if ratio > 0.0:
        raise ValueError("upper partials take over the bowed B3 attack")
    reattack = playback.seconds_at(417.0, tempo) - origin
    samples = string_samples(frames, 1, reattack + 0.73, reattack + 0.97)
    check_octave(samples, "repeated A3 on G", 220.0)


def check_open_returns(options: argparse.Namespace, root: Path) -> None:
    frames = render_strings(options, root, 184, 193)
    tempo = playback.parse_tempo(options.performance)
    bars, strokes = playback.parse_score(options.score)
    origin = playback.seconds_at(playback.active_stroke(strokes, bars[184]).start, tempo)
    first = playback.seconds_at(555.72, tempo) - origin
    last = playback.seconds_at(556.43, tempo) - origin
    check_octave(string_samples(frames, 3, first, last), "returning open A", 440.0)
    # Check the E sustain after the roll and the bow's settling time.
    first = playback.seconds_at(571.0, tempo) - origin
    last = playback.seconds_at(571.40, tempo) - origin
    check_octave(string_samples(frames, 4, first, last), "returning open E", 659.25511382574)


def check_stopped_e_return(options: argparse.Namespace, root: Path) -> None:
    tempo = playback.parse_tempo(options.performance)
    bars, strokes = playback.parse_score(options.score)
    for start_bar, end_bar, notes in (
            (187, 190, (("first rolled F sharp 5", 564.75, 565.20),)),
            (189, 192, (("later rolled F sharp 5", 569.53, 569.90),)),
            (183, 192, (("first short F sharp 5", 565.77, 565.99),
                        ("second short F sharp 5", 568.80, 568.98)))):
        frames = render_strings(options, root, start_bar, end_bar)
        origin = playback.seconds_at(
            playback.active_stroke(strokes, bars[start_bar]).start, tempo)
        for label, first, last in notes:
            start = playback.seconds_at(first, tempo) - origin
            end = playback.seconds_at(last, tempo) - origin
            check_octave(string_samples(frames, 4, start, end), label, 739.98884542327)


def check_octave(samples: list[int], label: str, wanted: float) -> None:
    frame = round(0.06 * common.RATE)
    ratios = []
    for first in range(0, len(samples) - frame + 1, frame):
        segment = samples[first:first + frame]
        pitch, periodicity = period_metrics(segment, wanted)
        powers = harmonic_powers(segment, pitch, 8)
        odd, even = sum(powers[::2]), sum(powers[1::2])
        if odd <= 0 or even <= 0 or periodicity < 0.8:
            raise ValueError(f"{label} does not sustain a stable pitch")
        ratios.append(10.0 * math.log10(even / odd))
    peak = max(ratios)
    print(f"{label}, strongest even-to-odd harmonic ratio {peak:.2f} dB")
    if peak > 8.0:
        raise ValueError(f"{label} locks an octave above the written note")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csound", required=True, type=Path)
    parser.add_argument("--module", required=True, type=Path)
    parser.add_argument("--csd", required=True, type=Path)
    parser.add_argument("--score", required=True, type=Path)
    parser.add_argument("--performance", required=True, type=Path)
    options = parser.parse_args()
    try:
        paths = (options.csound, options.module, options.csd, options.score,
                 options.performance)
        if any(not path.resolve().is_file() for path in paths):
            raise ValueError("a Chaconne contact input is missing")
        verify_opening_pair(options.score.resolve())
        with tempfile.TemporaryDirectory(
                prefix="hlolli-bach-contact-") as folder:
            root = Path(folder)
            include = root / "window.inc"
            text, before, entry, late = short_window(
                options.score.resolve(), options.performance.resolve())
            include.write_text(text, encoding="utf-8")
            output = root / "window.wav"
            csd = root / "contact.csd"
            trace_score(options.csd.resolve(), csd)
            log = common.render(
                options.csound.resolve(), options.module.resolve(),
                csd, include, output, ("BODY_LEVEL=0",))
            check_controls(log, entry[0], late[1])
            samples = common.read_mono(output)
            before_rms = common.rms(samples, before)
            entry_rms = common.rms(samples, entry)
            late_rms = common.rms(samples, late)
            check_chord_rolls(options, root)
            check_stopped_g_attack(options, root)
            check_open_returns(options, root)
            check_stopped_e_return(options, root)
        entry_deficit = 20.0 * math.log10(before_rms / entry_rms)
        # The rail can settle after the bow change even with flat commands.
        swell = 20.0 * math.log10(late_rms / entry_rms)
        print(f"dotted-short entry deficit {entry_deficit:.2f} dB")
        print(f"dotted-short internal swell {swell:.2f} dB")
        failures = []
        if entry_deficit > ENTRY_LIMIT_DB:
            failures.append("the short note loses contact at its onset")
        if failures:
            for failure in failures:
                print(f"FAIL: {failure}")
            return 1
        print("Chaconne opening contact continuity passed")
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired,
            wave.Error) as error:
        print(f"run_chaconne_contact_test.py: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
