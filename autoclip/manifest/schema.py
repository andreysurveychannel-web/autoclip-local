from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class ClipScores:
    total: float
    audio: float = 0.0
    motion: float = 0.0
    action: float = 0.0


@dataclass(slots=True)
class ReframeInfo:
    mode: str = "center"
    quality: float = 0.0
    track_path: str | None = None


@dataclass(slots=True)
class ManifestItem:
    video: str
    rank: int
    start: float
    end: float
    scene_id: int
    duplicate_group_id: int
    scores: ClipScores
    audio_events: list[dict] = field(default_factory=list)
    reframe: ReframeInfo = field(default_factory=ReframeInfo)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["start"] = round(float(self.start), 3)
        data["end"] = round(float(self.end), 3)
        data["scores"] = {
            "total": round(float(self.scores.total), 4),
            "audio": round(float(self.scores.audio), 4),
            "motion": round(float(self.scores.motion), 4),
            "action": round(float(self.scores.action), 4),
        }
        data["reframe"]["quality"] = round(float(self.reframe.quality), 4)
        return data
