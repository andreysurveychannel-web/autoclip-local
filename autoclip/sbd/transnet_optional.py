from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger(__name__)


def detect_scene_cuts_transnet(path: Path) -> list[tuple[float, float]]:
    """
    Optional TransNetV2 integration.
    Returns [] when transnet isn't available (caller should fallback).
    """
    try:
        # The exact runtime API can vary across forks/distributions.
        # We keep this optional and safe: if unavailable, return empty.
        from transnetv2 import TransNetV2  # type: ignore
        import cv2  # type: ignore
        import numpy as np  # type: ignore
    except Exception:
        log.info("TransNetV2 is not installed; using fallback SBD")
        return []

    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if fps <= 0:
        cap.release()
        return []

    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame = cv2.resize(frame, (48, 27), interpolation=cv2.INTER_AREA)
        frames.append(frame)
    cap.release()

    if not frames:
        return []

    try:
        model = TransNetV2()
        # Common API pattern from reference implementation:
        # single_frame_pred, all_frame_pred = model.predict_video(frames)
        pred = model.predict_video(np.asarray(frames))[1]
    except Exception as e:
        log.warning("TransNetV2 inference failed (%s); using fallback SBD", e)
        return []

    cuts: list[tuple[float, float]] = []
    for i, p in enumerate(pred):
        score = float(p[0] if hasattr(p, "__len__") else p)
        if score >= 0.5:
            t = i / fps
            cuts.append((t, score))

    return cuts
