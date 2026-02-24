from __future__ import annotations

import logging
import re
from pathlib import Path

from autoclip.manifest.io import read_manifest_jsonl
from autoclip.media.ffmpeg import export_clip_center_crop, export_clip_with_dynamic_crop
from autoclip.media.probe import probe_video
from autoclip.models.yolo_subject import detect_subject_center, detect_subject_centers
from autoclip.reframe.crop import (
    compute_crop_rect,
    crop_rects_to_ffmpeg_x_expr,
    smooth_crop_rects,
)

log = logging.getLogger(__name__)


def run_export(
    manifest_path: Path,
    out_dir: Path,
    selector: str = "rank<=12",
    width: int = 1080,
    height: int = 1920,
    video_encoder: str = "libx264",
    reframe_mode: str = "auto",
    device: str = "cuda",
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = read_manifest_jsonl(manifest_path)
    selected = _select_rows(rows, selector)
    if not selected:
        log.warning("No rows selected by selector: %s", selector)
        return

    for i, row in enumerate(selected, start=1):
        video = Path(row["video"])
        start = float(row["start"])
        end = float(row["end"])
        rank = int(row.get("rank", i))
        out_path = out_dir / f"clip_{rank:03d}.mp4"

        meta = probe_video(video)

        used_mode = reframe_mode
        if reframe_mode in {"auto", "yolo"}:
            # dynamic trajectory (sampled centers over clip)
            step = 0.75
            times: list[float] = []
            t = start
            while t <= end:
                times.append(t)
                t += step
            if not times:
                times = [start]

            centers = detect_subject_centers(video, times, device=device)
            rects = []
            last_center = None
            for c in centers:
                if c is not None:
                    last_center = c
                if last_center is None:
                    rects.append(
                        compute_crop_rect(
                            src_w=meta.width,
                            src_h=meta.height,
                            out_w=width,
                            out_h=height,
                        )
                    )
                else:
                    rects.append(
                        compute_crop_rect(
                            src_w=meta.width,
                            src_h=meta.height,
                            out_w=width,
                            out_h=height,
                            center_x=last_center.x,
                            center_y=last_center.y,
                        )
                    )

            if rects and any(c is not None for c in centers):
                smoothed = smooth_crop_rects(rects, alpha=0.35)
                crop_w_expr, crop_x_expr = crop_rects_to_ffmpeg_x_expr(smoothed, step_sec=step)
                export_clip_with_dynamic_crop(
                    video_path=video,
                    out_path=out_path,
                    start=start,
                    end=end,
                    width=width,
                    height=height,
                    crop_w_expr=crop_w_expr,
                    crop_x_expr=crop_x_expr,
                    encoder=video_encoder,
                )
                used_mode = "yolo_dynamic"
            else:
                # single-point fallback
                center = detect_subject_center(video, start=start, end=end, device=device)
                if center is not None:
                    crop = compute_crop_rect(
                        src_w=meta.width,
                        src_h=meta.height,
                        out_w=width,
                        out_h=height,
                        center_x=center.x,
                        center_y=center.y,
                    )
                    export_clip_with_dynamic_crop(
                        video_path=video,
                        out_path=out_path,
                        start=start,
                        end=end,
                        width=width,
                        height=height,
                        crop_w_expr=str(crop.w),
                        crop_x_expr=str(crop.x),
                        encoder=video_encoder,
                    )
                    used_mode = "yolo"
                else:
                    if reframe_mode == "yolo":
                        raise RuntimeError(
                            "Requested --reframe yolo, but YOLO detection unavailable. "
                            "Install optional deps and ensure model download works."
                        )
                    export_clip_center_crop(
                        video_path=video,
                        out_path=out_path,
                        start=start,
                        end=end,
                        width=width,
                        height=height,
                        encoder=video_encoder,
                    )
                    used_mode = "center"

        else:
            export_clip_center_crop(
                video_path=video,
                out_path=out_path,
                start=start,
                end=end,
                width=width,
                height=height,
                encoder=video_encoder,
            )
            used_mode = "center"

        log.info(
            "Exported rank=%d [%.2f-%.2f] mode=%s -> %s",
            rank,
            start,
            end,
            used_mode,
            out_path,
        )


def _select_rows(rows: list[dict], selector: str) -> list[dict]:
    selector = (selector or "").strip()
    if not selector:
        return rows
    m = re.fullmatch(r"rank<=\s*(\d+)", selector)
    if m:
        max_rank = int(m.group(1))
        return [r for r in rows if int(r.get("rank", 10**9)) <= max_rank]
    return rows
