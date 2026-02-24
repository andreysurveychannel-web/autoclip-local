from __future__ import annotations

from dataclasses import dataclass

from autoclip.media.audio import interval_event_means, interval_mean
from autoclip.pipeline.candidates import Candidate


@dataclass(slots=True)
class ScoredCandidate:
    candidate: Candidate
    total: float
    audio: float
    motion: float
    laughter_like: float = 0.0
    impact_like: float = 0.0
    excitement_like: float = 0.0
    action: float = 0.0


def score_candidates(
    candidates: list[Candidate],
    audio_timeline: list[float],
    audio_step_sec: float,
    audio_events_timeline: list[dict[str, float]] | None = None,
    variant: str = "balanced",
) -> list[ScoredCandidate]:
    scored: list[ScoredCandidate] = []
    for c in candidates:
        audio = interval_mean(audio_timeline, audio_step_sec, c.start, c.end)
        ev = interval_event_means(audio_events_timeline or [], audio_step_sec, c.start, c.end)
        laughter_like = float(ev.get("laughter_like", 0.0))
        impact_like = float(ev.get("impact_like", 0.0))
        excitement_like = float(ev.get("excitement_like", 0.0))

        motion = min(1.0, max(0.0, c.scene_score * 1.8))

        duration_bonus = 1.0 if (c.end - c.start) >= 12 else 0.5
        event_boost = 0.45 * impact_like + 0.35 * excitement_like + 0.20 * laughter_like

        if variant == "fast":
            total = 0.58 * audio + 0.32 * motion + 0.10 * duration_bonus
        elif variant == "hq":
            total = 0.35 * audio + 0.30 * motion + 0.25 * event_boost + 0.10 * duration_bonus
        else:
            total = 0.45 * audio + 0.30 * motion + 0.15 * event_boost + 0.10 * duration_bonus

        scored.append(
            ScoredCandidate(
                candidate=c,
                total=total,
                audio=audio,
                motion=motion,
                laughter_like=laughter_like,
                impact_like=impact_like,
                excitement_like=excitement_like,
                action=0.0,
            )
        )
    return scored


def temporal_nms(
    items: list[ScoredCandidate],
    topk: int,
    iou_threshold: float = 0.6,
) -> list[ScoredCandidate]:
    ranked = sorted(items, key=lambda x: x.total, reverse=True)
    selected: list[ScoredCandidate] = []

    for cand in ranked:
        keep = True
        for prev in selected:
            if _temporal_iou(
                cand.candidate.start,
                cand.candidate.end,
                prev.candidate.start,
                prev.candidate.end,
            ) >= iou_threshold:
                keep = False
                break
        if keep:
            selected.append(cand)
        if len(selected) >= topk:
            break
    return selected


def _temporal_iou(a0: float, a1: float, b0: float, b1: float) -> float:
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    union = max(a1, b1) - min(a0, b0)
    if union <= 0:
        return 0.0
    return inter / union
