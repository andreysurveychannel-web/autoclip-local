from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class VideoMeta:
    path: str
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool


def probe_video(path: Path) -> VideoMeta:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height,r_frame_rate",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=True,
    )
    data = json.loads(proc.stdout)

    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    width = 0
    height = 0
    fps = 0.0
    has_audio = False

    for stream in data.get("streams", []):
        stype = stream.get("codec_type")
        if stype == "audio":
            has_audio = True
        if stype == "video" and width == 0:
            width = int(stream.get("width") or 0)
            height = int(stream.get("height") or 0)
            fps = _parse_fps(stream.get("r_frame_rate", "0/1"))

    return VideoMeta(
        path=str(path),
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        has_audio=has_audio,
    )


def _parse_fps(value: str) -> float:
    try:
        num, den = value.split("/")
        n = float(num)
        d = float(den)
        return n / d if d else 0.0
    except Exception:
        return 0.0
