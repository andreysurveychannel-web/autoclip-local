from __future__ import annotations

import argparse
import sys
from pathlib import Path

from autoclip.pipeline.export import run_export
from autoclip.pipeline.scan import run_scan
from autoclip.util.logging import setup_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autoclip",
        description="Local-first automatic short vertical clip cutter",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Analyze videos and produce manifest.jsonl")
    scan.add_argument("--input", required=True, help="Input video file or directory")
    scan.add_argument("--output", default="out", help="Output directory")
    scan.add_argument("--cache", default="cache", help="Cache directory")
    scan.add_argument("--glob", default="*.mp4", help="Glob for recursive directory scan")
    scan.add_argument("--min-clip", type=float, default=10.0)
    scan.add_argument("--max-clip", type=float, default=45.0)
    scan.add_argument("--topk", type=int, default=20)
    scan.add_argument("--scene-threshold", type=float, default=0.35)
    scan.add_argument(
        "--sbd-backend",
        choices=["auto", "ffmpeg", "transnet"],
        default="auto",
        help="Shot boundary backend: auto, ffmpeg, transnet(optional)",
    )
    scan.add_argument("--variant", choices=["fast", "balanced", "hq"], default="balanced")

    export = sub.add_parser("export", help="Export clips from manifest")
    export.add_argument("--manifest", required=True, help="Path to manifest.jsonl")
    export.add_argument("--outdir", default="out/clips", help="Directory for exported clips")
    export.add_argument("--select", default="rank<=12", help="Simple selector, e.g. rank<=12")
    export.add_argument("--width", type=int, default=1080)
    export.add_argument("--height", type=int, default=1920)
    export.add_argument("--video-encoder", default="libx264", help="libx264 or h264_nvenc")
    export.add_argument(
        "--reframe",
        choices=["center", "auto", "yolo"],
        default="auto",
        help="Reframe mode: center, auto (yolo->center fallback), yolo",
    )
    export.add_argument("--device", default="cuda", help="Model device for optional yolo reframe")

    return parser


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "scan":
        run_scan(
            input_path=Path(args.input),
            output_dir=Path(args.output),
            cache_dir=Path(args.cache),
            glob_pattern=args.glob,
            min_clip=args.min_clip,
            max_clip=args.max_clip,
            topk=args.topk,
            scene_threshold=args.scene_threshold,
            variant=args.variant,
            sbd_backend=args.sbd_backend,
        )
        return 0

    if args.command == "export":
        run_export(
            manifest_path=Path(args.manifest),
            out_dir=Path(args.outdir),
            selector=args.select,
            width=args.width,
            height=args.height,
            video_encoder=args.video_encoder,
            reframe_mode=args.reframe,
            device=args.device,
        )
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
