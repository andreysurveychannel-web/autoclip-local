from __future__ import annotations

from dataclasses import asdict
import json
import logging
from pathlib import Path

from autoclip.manifest.io import write_manifest_jsonl
from autoclip.manifest.schema import ClipScores, ManifestItem, ReframeInfo
from autoclip.media.audio import derive_event_timeline, wav_energy_timeline
from autoclip.media.ffmpeg import extract_audio_wav
from autoclip.media.probe import probe_video
from autoclip.pipeline.candidates import generate_candidates
from autoclip.pipeline.scoring import score_candidates, temporal_nms
from autoclip.sbd.ffmpeg_scene import cuts_to_scenes, detect_scene_cuts
from autoclip.sbd.transnet_optional import detect_scene_cuts_transnet
from autoclip.util.hash import video_cache_id

log = logging.getLogger(__name__)


def run_scan(
    input_path: Path,
    output_dir: Path,
    cache_dir: Path,
    glob_pattern: str = "*.mp4",
    min_clip: float = 10.0,
    max_clip: float = 45.0,
    topk: int = 20,
    scene_threshold: float = 0.35,
    variant: str = "balanced",
    sbd_backend: str = "auto",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    videos = _collect_videos(input_path, glob_pattern)
    if not videos:
        raise FileNotFoundError(f"No videos found in {input_path} with glob={glob_pattern}")

    log.info("Found %d video(s) for scan", len(videos))
    all_scored_items: list[tuple[str, object, object]] = []

    for video in videos:
        video_id = video_cache_id(video)
        v_cache = cache_dir / video_id
        v_cache.mkdir(parents=True, exist_ok=True)

        meta = probe_video(video)
        _save_json(v_cache / "meta.json", asdict(meta))

        cuts, used_sbd = _detect_cuts(
            video=video,
            scene_threshold=scene_threshold,
            variant=variant,
            sbd_backend=sbd_backend,
        )
        scenes = cuts_to_scenes(meta.duration, cuts)
        _save_json(
            v_cache / "scenes.json",
            [
                {"start": round(s, 3), "end": round(e, 3), "boundary_score": round(b, 4)}
                for s, e, b in scenes
            ],
        )

        candidates = generate_candidates(scenes, min_clip=min_clip, max_clip=max_clip)
        if not candidates:
            log.warning("No candidates generated for %s", video)
            continue

        audio_timeline: list[float] = []
        audio_events_timeline: list[dict[str, float]] = []
        audio_step = 1.0
        if meta.has_audio:
            wav_path = v_cache / "audio.wav"
            extract_audio_wav(video, wav_path, sample_rate=16000)
            audio_timeline, audio_step = wav_energy_timeline(wav_path, window_sec=1.0)
            audio_events_timeline = derive_event_timeline(audio_timeline)
            _save_json(
                v_cache / "audio_energy.json",
                {
                    "step_sec": audio_step,
                    "timeline": [round(float(x), 5) for x in audio_timeline],
                    "events": audio_events_timeline,
                },
            )

        scored = score_candidates(
            candidates,
            audio_timeline,
            audio_step,
            audio_events_timeline=audio_events_timeline,
            variant=variant,
        )
        selected = temporal_nms(scored, topk=max(1, int(topk)), iou_threshold=0.6)
        _save_json(
            v_cache / "selected.json",
            [
                {
                    "start": round(x.candidate.start, 3),
                    "end": round(x.candidate.end, 3),
                    "scene_id": x.candidate.scene_id,
                    "total": round(x.total, 4),
                    "audio": round(x.audio, 4),
                    "motion": round(x.motion, 4),
                    "laughter_like": round(x.laughter_like, 4),
                    "impact_like": round(x.impact_like, 4),
                    "excitement_like": round(x.excitement_like, 4),
                }
                for x in selected
            ],
        )

        for x in selected:
            all_scored_items.append((str(video), meta, x))

    all_scored_items.sort(key=lambda t: t[2].total, reverse=True)
    final = all_scored_items[: max(1, int(topk))]

    manifest_items: list[ManifestItem] = []
    for rank, (video, _meta, x) in enumerate(final, start=1):
        manifest_items.append(
            ManifestItem(
                video=video,
                rank=rank,
                start=x.candidate.start,
                end=x.candidate.end,
                scene_id=x.candidate.scene_id,
                duplicate_group_id=x.candidate.duplicate_group_id,
                scores=ClipScores(
                    total=x.total,
                    audio=x.audio,
                    motion=x.motion,
                    action=x.action,
                ),
                audio_events=[
                    {"label": "audio_energy", "p": round(x.audio, 4)},
                    {"label": "laughter_like", "p": round(x.laughter_like, 4)},
                    {"label": "impact_like", "p": round(x.impact_like, 4)},
                    {"label": "excitement_like", "p": round(x.excitement_like, 4)},
                ],
                reframe=ReframeInfo(mode="center", quality=0.0, track_path=None),
            )
        )

    manifest_path = output_dir / "manifest.jsonl"
    write_manifest_jsonl(manifest_path, manifest_items)
    _save_json(
        output_dir / "scan_summary.json",
        {
            "variant": variant,
            "sbd_backend": sbd_backend,
            "videos": [str(v) for v in videos],
            "clips": len(manifest_items),
            "manifest": str(manifest_path),
        },
    )
    log.info("Scan complete. Wrote %d clips to %s", len(manifest_items), manifest_path)


def _collect_videos(input_path: Path, glob_pattern: str) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    if not input_path.exists():
        return []
    return sorted([p for p in input_path.rglob(glob_pattern) if p.is_file()])


def _save_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def _detect_cuts(
    video: Path,
    scene_threshold: float,
    variant: str,
    sbd_backend: str,
) -> tuple[list[tuple[float, float]], str]:
    backend = (sbd_backend or "auto").lower().strip()
    if backend not in {"auto", "ffmpeg", "transnet"}:
        backend = "auto"

    if backend == "ffmpeg":
        return detect_scene_cuts(video, threshold=scene_threshold), "ffmpeg"

    if backend == "transnet":
        cuts = detect_scene_cuts_transnet(video)
        if cuts:
            return cuts, "transnet"
        return detect_scene_cuts(video, threshold=scene_threshold), "ffmpeg_fallback"

    # auto: prefer TransNet for balanced/hq, fallback to ffmpeg
    if variant in {"balanced", "hq"}:
        cuts = detect_scene_cuts_transnet(video)
        if cuts:
            return cuts, "transnet"
    return detect_scene_cuts(video, threshold=scene_threshold), "ffmpeg"
