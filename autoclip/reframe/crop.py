from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class CropRect:
    x: int
    y: int
    w: int
    h: int


def smooth_crop_rects(rects: list[CropRect], alpha: float = 0.35) -> list[CropRect]:
    """EMA smoothing to reduce jitter of dynamic reframe trajectory."""
    if not rects:
        return []
    alpha = max(0.01, min(1.0, float(alpha)))

    out: list[CropRect] = [rects[0]]
    fx = float(rects[0].x)
    fy = float(rects[0].y)
    fw = float(rects[0].w)
    fh = float(rects[0].h)
    for r in rects[1:]:
        fx = alpha * float(r.x) + (1.0 - alpha) * fx
        fy = alpha * float(r.y) + (1.0 - alpha) * fy
        fw = alpha * float(r.w) + (1.0 - alpha) * fw
        fh = alpha * float(r.h) + (1.0 - alpha) * fh
        out.append(CropRect(x=int(round(fx)), y=int(round(fy)), w=int(round(fw)), h=int(round(fh))))
    return out


def crop_rects_to_ffmpeg_x_expr(rects: list[CropRect], step_sec: float) -> tuple[str, str]:
    """
    Build piecewise FFmpeg expression:
      x='if(between(t,t0,t1),x0,if(between(...),x1,x_last))'
    Returns (crop_w_expr, crop_x_expr).
    """
    if not rects:
        return "ih*9/16", "(iw-ih*9/16)/2"

    step = max(0.05, float(step_sec))
    crop_w = str(max(1, int(rects[0].w)))

    terms: list[str] = []
    for i, r in enumerate(rects):
        t0 = i * step
        t1 = (i + 1) * step
        x = max(0, int(r.x))
        terms.append(f"if(between(t,{t0:.3f},{t1:.3f}),{x},")

    last_x = max(0, int(rects[-1].x))
    expr = "".join(terms) + str(last_x) + (")" * len(terms))
    return crop_w, expr


def compute_crop_rect(
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    center_x: float | None = None,
    center_y: float | None = None,
) -> CropRect:
    """Largest crop in source that matches target aspect ratio."""
    if src_w <= 0 or src_h <= 0:
        return CropRect(0, 0, 1, 1)

    target_ar = float(out_w) / float(out_h)
    src_ar = float(src_w) / float(src_h)

    if src_ar >= target_ar:
        crop_h = src_h
        crop_w = int(round(crop_h * target_ar))
    else:
        crop_w = src_w
        crop_h = int(round(crop_w / target_ar))

    crop_w = max(1, min(crop_w, src_w))
    crop_h = max(1, min(crop_h, src_h))

    if center_x is None:
        center_x = src_w / 2.0
    if center_y is None:
        center_y = src_h / 2.0

    x = int(round(center_x - crop_w / 2))
    y = int(round(center_y - crop_h / 2))

    x = max(0, min(x, src_w - crop_w))
    y = max(0, min(y, src_h - crop_h))

    return CropRect(x=x, y=y, w=crop_w, h=crop_h)
