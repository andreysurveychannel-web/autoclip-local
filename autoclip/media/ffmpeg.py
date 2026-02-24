from __future__ import annotations

import logging
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)


def run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", *args]
    log.debug("Running ffmpeg: %s", " ".join(cmd))
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()}")


def extract_audio_wav(video_path: Path, wav_path: Path, sample_rate: int = 16000) -> None:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-acodec",
            "pcm_s16le",
            str(wav_path),
        ]
    )


def export_clip_center_crop(
    video_path: Path,
    out_path: Path,
    start: float,
    end: float,
    width: int,
    height: int,
    encoder: str = "libx264",
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.01, end - start)
    crop_expr = "crop='ih*9/16:ih:(iw-ih*9/16)/2:0'"
    vf = f"{crop_expr},scale={width}:{height}:flags=lanczos,format=yuv420p"

    run_ffmpeg(
        [
            "-ss",
            f"{start:.3f}",
            "-i",
            str(video_path),
            "-t",
            f"{duration:.3f}",
            "-vf",
            vf,
            "-c:v",
            encoder,
            "-preset",
            "medium" if encoder == "libx264" else "p5",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )


def export_clip_with_dynamic_crop(
    video_path: Path,
    out_path: Path,
    start: float,
    end: float,
    width: int,
    height: int,
    crop_w_expr: str,
    crop_x_expr: str,
    encoder: str = "libx264",
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.01, end - start)
    crop_expr = f"crop='{crop_w_expr}':ih:'{crop_x_expr}':0"
    vf = f"{crop_expr},scale={width}:{height}:flags=lanczos,format=yuv420p"

    run_ffmpeg(
        [
            "-ss",
            f"{start:.3f}",
            "-i",
            str(video_path),
            "-t",
            f"{duration:.3f}",
            "-vf",
            vf,
            "-c:v",
            encoder,
            "-preset",
            "medium" if encoder == "libx264" else "p5",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )


def export_clip_custom_crop(
    video_path: Path,
    out_path: Path,
    start: float,
    end: float,
    width: int,
    height: int,
    crop_w: int,
    crop_h: int,
    crop_x: int,
    crop_y: int,
    encoder: str = "libx264",
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.01, end - start)
    vf = (
        f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"
        f"scale={width}:{height}:flags=lanczos,format=yuv420p"
    )

    run_ffmpeg(
        [
            "-ss",
            f"{start:.3f}",
            "-i",
            str(video_path),
            "-t",
            f"{duration:.3f}",
            "-vf",
            vf,
            "-c:v",
            encoder,
            "-preset",
            "medium" if encoder == "libx264" else "p5",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )
