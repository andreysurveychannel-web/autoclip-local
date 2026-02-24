# Autoclip Local (MVP+ Improved Skeleton)

Локальный CLI-конвейер для автонарезки коротких вертикальных клипов из длинных видео:

- `scan` — анализ видео, генерация кандидатов, скоринг, `manifest.jsonl`
- `export` — экспорт клипов в 9:16 (`1080x1920`) через FFmpeg
- `reframe` — режим `auto`: dynamic YOLO-tracking попытка + fallback в центр-кроп

## Что реализовано сейчас

- Локальный scan-пайплайн:
  - `ffprobe` метаданные
  - SBD через backend `auto|ffmpeg|transnet` (TransNetV2 опционально, с fallback)
  - генерация кандидатов по сценам
  - аудио-энергия (RMS) + heuristic event features (`laughter_like`, `impact_like`, `excitement_like`)
  - fusion score (variant-aware) + temporal NMS
  - запись `out/manifest.jsonl`
- Export-пайплайн:
  - нарезка по таймкодам
  - вертикальный crop + scale в 9:16
  - AAC аудио, H.264 видео
- Auto-reframe v1:
  - динамическая траектория по sampled timestamps (YOLO)
  - EMA сглаживание crop-окна
  - piecewise dynamic FFmpeg crop expression
  - fallback на центр-кроп при отсутствии модели/детекций

## Требования

- Python 3.10+
- FFmpeg/ffprobe в PATH

Опционально для авто-рефрейма через YOLO:

- `pip install -e .[reframe]`

Опционально для TransNetV2 backend (зависит от конкретной сборки):

- установить `transnetv2`, `opencv-python`, `numpy`

## Установка

```bash
pip install -e .
```

или с опциональным рефреймом:

```bash
pip install -e .[reframe]
```

## Использование

### 1) Scan

```bash
python -m autoclip.cli scan \
  --input input \
  --output out \
  --cache cache \
  --topk 20 \
  --min-clip 10 \
  --max-clip 45 \
  --scene-threshold 0.35 \
  --variant balanced \
  --sbd-backend auto
```

Результаты:

- `out/manifest.jsonl`
- `out/scan_summary.json`
- `cache/<video_id>/*`

### 2) Export

```bash
python -m autoclip.cli export \
  --manifest out/manifest.jsonl \
  --outdir out/clips \
  --select "rank<=12" \
  --width 1080 --height 1920 \
  --reframe auto \
  --video-encoder libx264
```

## Формат manifest (пример)

Каждая строка в `manifest.jsonl` — JSON с полями:

- `video`, `rank`, `start`, `end`
- `scene_id`, `duplicate_group_id`
- `scores`: `total/audio/motion/action`
- `audio_events` (в т.ч. `laughter_like/impact_like/excitement_like`)
- `reframe`

## Дальше по roadmap

- MMAction2 rerank top-K (видео-temporal ветка)
- трекинг несколькими объектами + более умный выбор главного субъекта
- выделенный MCP-сервер (`scan/export`) поверх текущих модулей
