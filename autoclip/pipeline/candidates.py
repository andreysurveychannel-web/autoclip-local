from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Candidate:
    start: float
    end: float
    scene_id: int
    scene_score: float
    duplicate_group_id: int


def generate_candidates(
    scenes: list[tuple[float, float, float]],
    min_clip: float,
    max_clip: float,
) -> list[Candidate]:
    candidates: list[Candidate] = []
    min_clip = max(1.0, float(min_clip))
    max_clip = max(min_clip, float(max_clip))

    for i, (start, end, boundary_score) in enumerate(scenes):
        duration = end - start
        if duration < min_clip:
            continue

        if duration <= max_clip:
            candidates.append(
                Candidate(
                    start=start,
                    end=end,
                    scene_id=i,
                    scene_score=float(boundary_score),
                    duplicate_group_id=i,
                )
            )
            continue

        step = max(3.0, min_clip * 0.75)
        pos = start
        seg_idx = 0
        while pos + min_clip <= end:
            seg_end = min(pos + max_clip, end)
            if seg_end - pos < min_clip:
                break
            candidates.append(
                Candidate(
                    start=pos,
                    end=seg_end,
                    scene_id=i,
                    scene_score=float(boundary_score),
                    duplicate_group_id=i * 1000 + seg_idx,
                )
            )
            pos += step
            seg_idx += 1

    return candidates
