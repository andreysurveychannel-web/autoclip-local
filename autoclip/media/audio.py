from __future__ import annotations

import math
import wave
from array import array
from pathlib import Path


def wav_energy_timeline(wav_path: Path, window_sec: float = 1.0) -> tuple[list[float], float]:
    """Returns normalized RMS timeline and timeline step in seconds."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        frames = wf.getnframes()
        raw = wf.readframes(frames)

    if sampwidth != 2:
        raise ValueError("Only 16-bit PCM WAV is supported")

    samples = array("h")
    samples.frombytes(raw)
    if channels > 1:
        mono = array("h", (samples[i] for i in range(0, len(samples), channels)))
    else:
        mono = samples

    step = max(0.1, float(window_sec))
    window = max(1, int(sample_rate * step))
    timeline: list[float] = []
    for i in range(0, len(mono), window):
        chunk = mono[i : i + window]
        if not chunk:
            continue
        sq = 0.0
        for x in chunk:
            sq += float(x) * float(x)
        rms = math.sqrt(sq / len(chunk))
        timeline.append(rms)

    if not timeline:
        return [], step

    m = max(timeline)
    if m <= 1e-12:
        return [0.0 for _ in timeline], step
    return [float(v / m) for v in timeline], step


def interval_mean(values: list[float], step_sec: float, start: float, end: float) -> float:
    if not values or end <= start:
        return 0.0
    i0 = max(0, int(start / step_sec))
    i1 = min(len(values), max(i0 + 1, int(math.ceil(end / step_sec))))
    chunk = values[i0:i1]
    if not chunk:
        return 0.0
    return float(sum(chunk) / len(chunk))


def derive_event_timeline(energy_timeline: list[float]) -> list[dict[str, float]]:
    """
    Heuristic event scores per window (0..1):
    - laughter_like: sustained high energy with moderate variation
    - impact_like: sharp positive jumps
    - excitement_like: high energy + high absolute variation
    """
    if not energy_timeline:
        return []

    events: list[dict[str, float]] = []
    prev = energy_timeline[0]
    for e in energy_timeline:
        delta = e - prev
        abs_delta = abs(delta)

        laughter_like = _clamp01(0.70 * e + 0.30 * (1.0 - abs_delta))
        impact_like = _clamp01(max(0.0, delta) * 2.2)
        excitement_like = _clamp01(0.55 * e + 0.45 * abs_delta)

        events.append(
            {
                "laughter_like": laughter_like,
                "impact_like": impact_like,
                "excitement_like": excitement_like,
            }
        )
        prev = e
    return events


def interval_event_means(
    events: list[dict[str, float]],
    step_sec: float,
    start: float,
    end: float,
) -> dict[str, float]:
    if not events or end <= start:
        return {
            "laughter_like": 0.0,
            "impact_like": 0.0,
            "excitement_like": 0.0,
        }

    i0 = max(0, int(start / step_sec))
    i1 = min(len(events), max(i0 + 1, int(math.ceil(end / step_sec))))
    chunk = events[i0:i1]
    if not chunk:
        return {
            "laughter_like": 0.0,
            "impact_like": 0.0,
            "excitement_like": 0.0,
        }

    sums = {"laughter_like": 0.0, "impact_like": 0.0, "excitement_like": 0.0}
    for row in chunk:
        for k in sums:
            sums[k] += float(row.get(k, 0.0))

    n = float(len(chunk))
    return {k: v / n for k, v in sums.items()}


def _clamp01(v: float) -> float:
    if v < 0.0:
        return 0.0
    if v > 1.0:
        return 1.0
    return float(v)
