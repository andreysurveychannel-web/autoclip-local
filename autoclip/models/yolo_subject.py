from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class SubjectCenter:
    x: float
    y: float
    confidence: float


def detect_subject_centers(
    video_path: Path,
    timestamps: list[float],
    device: str = "cuda",
) -> list[SubjectCenter | None]:
    """Best-effort per-timestamp person centers using YOLOv8."""
    if not timestamps:
        return []

    try:
        from ultralytics import YOLO
    except Exception:
        return [None for _ in timestamps]

    model = YOLO("yolov8n.pt")
    out: list[SubjectCenter | None] = []

    with tempfile.TemporaryDirectory(prefix="autoclip_frames_") as td:
        tmp = Path(td)
        for i, t in enumerate(timestamps):
            t = max(0.0, float(t))
            frame_path = tmp / f"frame_{i:04d}.jpg"
            cmd_frame = [
                "ffmpeg",
                "-y",
                "-ss",
                f"{t:.3f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                str(frame_path),
            ]
            proc = subprocess.run(
                cmd_frame,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
            )
            if proc.returncode != 0 or not frame_path.exists():
                out.append(None)
                continue

            try:
                results = model.predict(
                    source=str(frame_path),
                    classes=[0],
                    conf=0.22,
                    device=device,
                    verbose=False,
                    stream=False,
                )
            except Exception:
                out.append(None)
                continue

            best = _pick_best_from_results(results)
            out.append(best)

    return out


def detect_subject_center(
    video_path: Path,
    start: float,
    end: float,
    device: str = "cuda",
) -> SubjectCenter | None:
    mid = max(0.0, (float(start) + float(end)) / 2.0)
    centers = detect_subject_centers(video_path, [mid], device=device)
    return centers[0] if centers else None


def _pick_best_from_results(results: object) -> SubjectCenter | None:
    best = None
    best_conf = -1.0
    for r in results:
        if not hasattr(r, "boxes") or r.boxes is None:
            continue
        for b in r.boxes:
            conf = float(b.conf.item()) if hasattr(b, "conf") else 0.0
            if conf < best_conf:
                continue
            xyxy = b.xyxy[0].tolist()
            x1, y1, x2, y2 = [float(v) for v in xyxy]
            cx = (x1 + x2) / 2.0
            cy = (y1 + y2) / 2.0
            best = SubjectCenter(x=cx, y=cy, confidence=conf)
            best_conf = conf
    return best
