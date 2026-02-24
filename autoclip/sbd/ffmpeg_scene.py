from __future__ import annotations

import re
import subprocess
from pathlib import Path

_PTS_RE = re.compile(r"pts_time:(?P<t>\d+(?:\.\d+)?)")
_SCORE_RE = re.compile(r"lavfi\.scene_score=(?P<s>\d+(?:\.\d+)?)")


def detect_scene_cuts(path: Path, threshold: float = 0.35) -> list[tuple[float, float]]:
    """Returns list of (timestamp_sec, score)."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(path),
        "-filter:v",
        f"select='gt(scene,{threshold})',metadata=print",
        "-an",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")

    cuts: list[tuple[float, float]] = []
    current_t: float | None = None
    for line in text.splitlines():
        m_t = _PTS_RE.search(line)
        if m_t:
            current_t = float(m_t.group("t"))
            continue
        m_s = _SCORE_RE.search(line)
        if m_s and current_t is not None:
            cuts.append((current_t, float(m_s.group("s"))))
            current_t = None
    cuts.sort(key=lambda x: x[0])
    return cuts


def cuts_to_scenes(duration: float, cuts: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
    """
    Convert cuts to scenes as (start, end, boundary_score).
    boundary_score refers to the cut score that ended the scene (0 for last scene).
    """
    if duration <= 0:
        return []

    scenes: list[tuple[float, float, float]] = []
    prev = 0.0
    for t, s in cuts:
        t = max(0.0, min(t, duration))
        if t - prev >= 0.05:
            scenes.append((prev, t, s))
        prev = t

    if duration - prev >= 0.05:
        scenes.append((prev, duration, 0.0))
    if not scenes:
        scenes = [(0.0, duration, 0.0)]
    return scenes
