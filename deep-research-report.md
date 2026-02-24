# Идеальное локально‑ориентированное приложение для автоматической нарезки коротких вертикальных клипов

## Исполнительное резюме

Идеальная система автонарезки коротких клипов для вертикальных платформ должна решать две главные задачи: **(а)** находить «смешные/экшен‑моменты» не по суррогатам (типа пиков громкости или одного только текста), а по **аудио‑визуальному содержанию** (что именно происходит и как это воспринимается), и **(б)** корректно переводить найденный фрагмент в вертикальный формат с **правильным кадрированием** (авторефрейминг, то есть автоматическое удержание главного объекта в кадре). Основной практический компромисс — между качеством «семантического» отбора моментов (требует видеомоделей во времени) и локальной производительностью (декодирование, инференс, перекодирование). Для локального-first решения целесообразно строить **многоступенчатый конвейер**: быстрый предварительный отбор кандидатов → более дорогая переранжировка (reranking) топ‑кандидатов → финальное кадрирование/экспорт через проверенный медиастек. citeturn5search12turn6search1turn7search4turn12view0turn3search0

Рекомендуемая «скелетная» архитектура: **FFmpeg‑бэкенд** для I/O и экспорта; детектор сцен/склеек (SBD, shot boundary detection) на базе либо классических метрик (PySceneDetect), либо нейросетевого детектора переходов (TransNet V2); мультимодальная оценка кандидатов комбинацией **аудиособытий** (AudioSet‑классификатор) и **видеопризнаков во времени** (action recognition / video transformer); модуль авторефрейминга на основе детекции/трекинга людей/лиц (YOLO + ByteTrack или MediaPipe‑лица). citeturn0search5turn0search14turn0search1turn12view0turn4search1turn5search0turn4search2turn4search7turn5search4turn8search3turn3search3

Отдельно важен режим интеграции с агентами: помимо CLI, полезен **client‑server режим под entity["organization","Cline","vscode agent + mcp"]** через MCP (Model Context Protocol): локальный сервер‑инструмент экспонирует операции «просканировать/оценить/нарезать», а агент принимает решения, не получая лишних данных. MCP формализует сообщения как JSON‑RPC 2.0 и поддерживает стандартные транспорты (stdio, streamable HTTP). citeturn15view0turn17search1turn17search7turn17search11turn15view1

---

## Цель и функциональные требования

Цель приложения: из длинных роликов автоматически выделять и экспортировать набор коротких клипов (например 10–60 секунд), оптимальных для вертикального просмотра, сохраняя исходную дорожку (без субтитров/эффектов/фильтров), и обеспечивая пакетную локальную обработку. Требование «смешные/экшен‑моменты» интерпретируем как задачу **video highlight detection (детекция хайлайтов: наиболее “интересных” моментов)** и/или **video summarization (суммаризация: выбор важнейших сегментов)**, где интересность субъективна и требует многократной разметки/прокси‑сигналов. citeturn1search3turn2search0turn1search1turn2search10turn2search3

Ключевые требования (как ограничения дизайна):

**Мультимодальность (аудио+видео) или видео‑только**  
Алгоритм обязан опираться на визуальные признаки и временную динамику (движение, действия, эмоции/реакции, контекст сцены), а аудио — усиливает уверенность (смех, крик, удар, аплодисменты), но не заменяет. Для аудио событий практичен предобученный классификатор по AudioSet (527 классов событий). citeturn8search3turn5search23turn5search4

**Корректный вертикальный экспорт: аспект/разрешение/кадрирование**  
Вертикальный формат 9:16 является «стандартным» для коротких вертикальных размещений; для рекламных требований entity["organization","TikTok","ads help center"] указывает вертикаль 9:16 как рекомендуемую и задаёт минимальные размеры (например ≥540×960) и контейнеры (.mp4/.mov и др.). citeturn6search1turn6search6  
Для экосистемы entity["company","Google","advertising + youtube"] в спецификациях по вертикальным видео упоминается 9:16 и 1080×1920 как типовой размер для Shorts‑плейсмента. citeturn7search4

**Пакетная обработка и локальность**  
Должны поддерживаться папки/маски файлов, многопроцессность, возобновление, кеширование признаков (features, то есть промежуточных эмбеддингов/скорингов), а также режим «не трогать исходники» (read‑only). Базовый медиастек — entity["organization","FFmpeg","multimedia framework"] как де‑факто стандарт для декодирования/кодирования и фильтров (crop/cropdetect и др.). citeturn0search5turn6search7

**CLI и client‑server режим “Cline/MCP”**  
CLI должен уметь: сканировать, строить кандидаты, ранжировать, резать, писать манифест, экспортировать клипы.  
Client‑server вариант: MCP‑сервер (локальный) предоставляет инструменты для агента. Документация entity["organization","Cline","vscode agent + mcp"] подчёркивает, что MCP‑серверы могут исполнять код в окружении пользователя и их нужно доверять. citeturn15view0turn17search1turn17search7

**Запрещено:** эффекты, субтитры, графика, «улучшайзинг» картинки. (Разрешены только: резка, кадрирование/скейл, перенос аудио, перекодирование.)

---

## Пользовательский сценарий и UX

Пользовательский поток должен быть одинаково понятен «непрофи» и инженеру, поэтому логика делится на две фазы: **анализ** и **экспорт**.

### Поток CLI

1) **Scan/Analyze:** пользователь указывает входные файлы/папку, пресет платформы (9:16), желаемую длину клипа и вариант качества (fast/balanced/hq). Система строит манифест кандидатов: таймкоды, скоринг, треки кадрирования, уверенность, диагностика.  
2) **Cut/Export:** пользователь подтверждает или просто запускает экспорт целиком по манифесту.  
3) **Cache:** по умолчанию сохраняются только лёгкие артефакты (JSON/Parquet, эмбеддинги, low‑fps превью), чтобы повторный прогон был быстрым.

Формат обмена (рекомендуемый минимум):  
- `manifest.jsonl` (одна строка = один клип/кандидат)  
- `clips/*.mp4` (H.264/AAC)  
- `cache/*` (эмбеддинги, метаданные сцен, треки объектов)

Рекомендации по кодированию на выход: придерживаться общих рекомендаций entity["company","YouTube","video platform"] по прогрессивной развёртке, H.264 High Profile, 4:2:0 и сохранению исходного FPS (частоты кадров) при кодировании. citeturn6search7turn7search15

### Поток MCP для агента (Cline)

Сценарий: агент (в IDE) просит «найди лучшие 12 клипов по папке», MCP‑сервер локально делает анализ, возвращает манифест и (опционально) мини‑thumbnail/превью, а агент выбирает/переупорядочивает и вызывает экспорт нужных сегментов. MCP специфицирует сообщения как JSON‑RPC 2.0, а транспорты включают stdio и streamable HTTP (типовой паттерн для локальных tool‑серверов). citeturn17search1turn17search7turn15view0

---

## Архитектуры и конвейеры

Ниже — три уровня архитектуры: от «простого пайплайна» до «агентной» (agentic, то есть с LLM‑координатором) оркестрации. Во всех вариантах важен принцип: **дорогие модели включаются только на коротком списке кандидатов**.

### Базовый конвейер (pipeline)

Конвейер (высокоуровнево):

- Декодирование видео/аудио (FFmpeg, аппаратное ускорение при наличии)  
- Shot boundary detection (детекция склеек/переходов)  
- Генерация кандидатов окон (sliding windows, то есть «скользящие окна») с привязкой к сценам/переходам  
- Извлечение признаков:
  - аудио события (AudioSet‑классификатор)
  - видеопризнаки во времени (action recognition / video transformer)
  - лица/эмоции (опционально)
- Слияние скорингов + NMS (non‑maximum suppression, подавление близких дублей)  
- Авторефрейминг (трекинг главного объекта, расчёт crop‑траектории)  
- Экспорт фрагментов (точные таймкоды, перекодирование)

Shot boundary detection можно реализовать:
- классически через entity["organization","PySceneDetect","python shot boundary detection"] (HSV‑разности, гистограммы, адаптивные детекторы), что простое и лёгкое. citeturn0search1turn0search14  
- нейросетево через entity["organization","TransNet V2","shot transition detection model"], где в репозитории приводятся F1‑оценки на нескольких бенчмарках и готовый inference. citeturn12view0turn4search1

Авторефрейминг (вертикаль из горизонтали) обычно требует детекции/трекинга объектов. Практичная связка: детектор entity["company","Ultralytics","yolo models"] (YOLOv8) + трекер entity["organization","ByteTrack","multi-object tracking"] для сглаженной траектории (чтобы crop не дёргался). citeturn5search0turn13view1turn4search2  
Если делать упор на «говорящую голову», можно заменить детектором лиц entity["organization","MediaPipe","ml solutions toolkit"] (BlazeFace‑бэкенд) и получать стабильно быстрые landmark‑ориентиры (ключевые точки лица). citeturn4search7turn9search11turn9search3

### Агентная оркестрация поверх пайплайна

LLM‑агент полезен не как «модель, которая сама режет видео», а как **оркестратор решений**:
- выбирает пресет длины/количества клипов,
- подбирает веса скоринга (смех важнее экшена, или наоборот),
- объясняет, почему клип выбран (на основе метаданных).

Для интеграции со средой агента разумно сделать MCP‑сервер: MCP — открытый стандарт (entity["company","Anthropic","ai company"] публикует введение; спецификация доступна публично), сообщения JSON‑RPC 2.0. citeturn17search9turn17search1turn17search11

### Рекомендуемые mermaid‑диаграммы

Диаграмма архитектуры (pipeline):

```mermaid
flowchart LR
  A[Input videos] --> B[Decode: video+audio]
  B --> C[Shot boundary detection]
  C --> D[Candidate windows generator]
  D --> E1[Audio events model]
  D --> E2[Temporal video model]
  D --> E3[Face/subject cues (optional)]
  E1 --> F[Score fusion + NMS]
  E2 --> F
  E3 --> F
  F --> G[Auto-reframe: detect+track]
  G --> H[Export clips (9:16 presets)]
  H --> I[Manifest + cache]
```

Диаграмма MCP‑режима:

```mermaid
sequenceDiagram
  participant Agent as IDE Agent
  participant MCP as Local MCP Server
  participant FS as Local Filesystem
  participant GPU as Compute (CPU/GPU)

  Agent->>MCP: scan(input_root, preset, variant)
  MCP->>FS: enumerate + read media
  MCP->>GPU: decode + infer + rank
  MCP-->>Agent: manifest + topK candidates
  Agent->>MCP: export(manifest, selection)
  MCP->>GPU: auto-reframe + encode
  MCP-->>Agent: exported file paths
```

---

## Модели и компоненты

Ниже — практическая «карта задач» и кандидаты моделей/библиотек (open‑source и локальные по умолчанию).

### Задачи видеопонимания во времени

Для «экшен‑моментов» нужны модели action recognition (распознавание действий) и/или video representation (видеопредставления, эмбеддинги). Типовые обучающие датасеты для действий — Kinetics (Kinetics‑400 описан как 400 классов, клипы ~10 секунд) и AVA (плотные спатио‑темпоральные разметки атомарных действий). citeturn8search0turn8search6

Для локальной реализации удобны готовые экосистемы:
- entity["organization","OpenMMLab","open source cv toolkit"] / MMAction2 как toolbox (набор моделей/конфигов) для video understanding. citeturn3search0turn3search8  
- entity["organization","PyTorchVideo","video deep learning library"] (библиотека компонентов/моделей/трансформов). citeturn3search1turn3search13

Кандидаты моделей:
- SlowFast — двухпоточная архитектура (медленная ветка для семантики + быстрая для движения), широко используется для действий. citeturn3search2turn3search6  
- VideoMAE — video transformer с masked autoencoding (маскирование «трубок» во времени/пространстве), часто как сильный видео‑энкодер для downstream задач. citeturn3search3turn3search7turn11search14  
- Видеофаундейшн‑модели типа InternVideo (семейство foundation моделей для видеопонимания). citeturn10search1turn10search9

### Аудио‑события (смех/удары/аплодисменты)

Практичный класс моделей: предобученные аудио‑классификаторы на AudioSet (онтология и крупный корпус), что позволяет метить события по окнам (например 1–2 секунды) и использовать их как сигнал интересности. citeturn8search3turn5search23  
Кандидаты:
- PANNs (предобученные CNN‑аудиомодели) с открытыми реализациями/весами. citeturn5search4turn5search1turn5search18  
- YAMNet (MobileNet‑подобная аудио‑модель на AudioSet). citeturn5search23turn5search2

Ограничение данных: AudioSet — YouTube‑происхождения и не является «полностью свободно распространяемым» как единый архив; это важно для стратегии обучения и воспроизводимости. citeturn8search15turn8search3

### Эмоции/реакции лица (как усилитель «смешного»)

Если контент часто содержит людей, полезны быстрые детекторы лиц и оценки выражений:
- BlazeFace описан как лёгкий детектор лиц для мобильных GPU с сверхвысокой скоростью, часто используется в MediaPipe. citeturn9search3turn9search11  
- OpenFace 2.0 — open‑source toolkit для landmark/head‑pose/Action Units (AU: «единицы действия» лицевых мышц, стандарт в аффективных вычислениях). citeturn9search10turn9search2  
- AffectNet — крупная база выражений лица в «дикой» среде (in the wild) для обучения/валидации. citeturn9search0

Важно: эмоции/смех по лицу — не универсальны (маски, ракурсы, геймплей без лиц), поэтому это **опциональный** канал.

### Таблица выбора моделей по задачам

| Подзадача | Назначение | Кандидаты (open‑source приоритет) | Почему это подходит локально | Риски/ограничения |
|---|---|---|---|---|
| Shot boundary detection | отделить сцены/склейки, улучшить окна кандидатов | entity["organization","PySceneDetect","python shot boundary detection"]; entity["organization","TransNet V2","shot transition detection model"] | PySceneDetect лёгкий и простой; TransNetV2 даёт сильное качество и готовый inference | PySceneDetect хуже на сложных переходах; TransNetV2 требует NN‑инференса и аккуратной интеграции citeturn0search14turn12view0turn4search1 |
| Audio events | детект «смех/аплодисменты/удар/крики» как сигнал интересности | PANNs; YAMNet | предобучены на AudioSet, быстры и не требуют ASR (распознавания речи) | шум/музыка дают ложные срабатывания; AudioSet не «единый свободный архив» citeturn5search4turn5search23turn8search15 |
| Action recognition / temporal video | распознать динамику/экшен | SlowFast; VideoMAE; MMAction2 zoo | даёт «семантическую» основу, лучше чем пик‑громкости | тяжёлые по compute; доменный сдвиг (domain shift: отличие вашего контента от обучающих данных) citeturn3search6turn3search7turn3search0 |
| Object/face cues for reframing | удержать важный объект в вертикальном crop | entity["company","Ultralytics","yolo models"] (YOLOv8); entity["organization","ByteTrack","multi-object tracking"]; entity["organization","MediaPipe","ml solutions toolkit"] | YOLO‑семейство имеет измеримые trade‑off «точность‑скорость» и экспорт в ONNX; MediaPipe сверхбыстрый для лиц | лицензии/коммерческое использование нужно проверять; ошибки детектора → “прыгающий” crop citeturn13view1turn4search2turn9search11 |

---

## Данные, обучение и дообучение

### Какие данные нужны для «моментности»

Есть три класса сигналов:

1) **Человеческая разметка интересности** (importance scores): классика video summarization. Примеры: SumMe (25 пользовательских видео; набор для оценки) и TVSum (50 видео, краудсорс‑оценки важности по шотам). citeturn2search0turn1search9turn1search5

2) **Разметка хайлайтов** (highlight vs non‑highlight): например исследования highlight detection (pairwise ranking) и персонализированные датасеты для GIF‑хайлайтов (PHD‑GIFs/PHD2). citeturn1search3turn2search3turn2search7

3) **Прокси‑сигналы поведения зрителей**: Mr. HiSum агрегирует метки хайлайтов из «Most replayed» статистик YouTube (то есть «где люди перематывают и пересматривают»). Это особенно полезно, потому что ближе к реальному потреблению коротких моментов. citeturn1search7turn2search10turn2search18

Вывод для продукта: если цель — **общая автонарезка** под разные жанры, наиболее практично начать с прокси‑сигналов (Mr. HiSum) + легкой доменной подстройки. Если цель — **узкий жанр** (например «шутки в подкастах на камеру» или «фраги в шутере»), потребуется доразметка вашего домена.

### Стратегии обучения (по возрастанию сложности)

**Стратегия A: без дообучения (zero‑train)**  
Собираем скоринг как ансамбль предобученных моделей (audio events + actionness + saliency) и подбираем веса на небольшом валидационном наборе (ручная проверка 100–300 клипов). Это самый быстрый путь к рабочему прототипу. Основание: предобученные видеомодели (SlowFast/VideoMAE) и аудио‑модели (AudioSet‑классификаторы) уже дают сильные признаки «что происходит». citeturn3search6turn3search7turn5search4turn8search3

**Стратегия B: лёгкое дообучение “head‑only”**  
Замораживаем энкодеры (audio/video), обучаем только небольшой «головной» слой (head: маленькая сеть поверх эмбеддингов) на задачу highlight scoring (регрессия/ранжирование). Это снижает потребность в GPU и данных, но улучшает ранжирование.

**Стратегия C: полноценное fine‑tune на хайлайты**  
Дообучаем видеомодель во времени на датасете хайлайтов (например Mr. HiSum) под вашу целевую длину клипа и жанр. Для субъективной «интересности» стоит использовать **pairwise ranking** (парное ранжирование: «клип A интереснее клипа B»), как в работах по highlight detection. citeturn1search3turn2search10

**Стратегия D: персонализация**  
Если у проекта есть понятие «вкус пользователя» (какие моменты он вырезает), можно опираться на идеи персонализированных хайлайтов (PHD2). citeturn2search7turn2search3

---

## Локальная производительность, ресурсы, I/O

### Декодирование и извлечение кадров

Самая частая причина «медленно» — не нейросети, а декодирование/перемотка. Для ускорения:
- Использовать FFmpeg как основу; при наличии GPU — аппаратное декодирование через NVDEC (поддержка нескольких кодеков и Windows/Linux; официальная документация NVIDIA описывает возможности). citeturn16search2turn16search6turn16search19  
- Для Python‑пайплайна полезны загрузчики кадров: entity["organization","PyAV","python ffmpeg bindings"] (биндинги к FFmpeg) или Decord (обёртка над аппаратными декодерами и удобный random access). citeturn16search0turn16search1

Практический приём для локальности: анализировать **низкий FPS** (например 2–8 fps) и/или уменьшенную сторону кадра (например 256–320 px по меньшей стороне), а экспорт делать из оригинала. Это резко снижает compute и I/O без критической потери качества выбора кандидатов, если модель правильно обучена/подобрана.

### Оценки латентности (ориентиры)

Ниже — ориентиры «порядка величин» для **1 часа 1080p** материала при анализе низким FPS и последующем экспорте выбранных клипов. Это не «гарантия», а инженерная оценка, зависящая от кодека, диска, GPU, батча и выбранных моделей.

- Shot boundary detection:
  - PySceneDetect: как правило близко к real‑time на CPU при умеренных настройках (легковесные метрики пиксельных изменений). citeturn0search14turn0search1  
  - TransNet V2: позиционируется как «fast shot transition detection», в репозитории показаны результаты на бенчмарках и готовые скрипты; практическая скорость обычно достаточна для больших архивов при разумном даунскейле входа. citeturn12view0turn4search1

- Детекция/трекинг объекта для рефрейма:
  - YOLO‑линейка имеет опубликованные таблицы задержек в ONNX/TensorRT по вариантам (n/s/m/…) и может быть подобрана под железо. citeturn13view1turn13view0  
  - BlazeFace/MediaPipe ориентирован на очень высокую скорость на мобильных GPU, что делает его хорошим кандидатом для трека «говорящей головы». citeturn9search3turn9search11

- Ускорение инференса:
  - если используется PyTorch‑стек, `torch.compile` описывается как способ ускорения кода через JIT‑компиляцию в оптимизированные kernel‑ы (с минимальными изменениями кода). citeturn16search7turn16search3

### Хранилище, кеш и форматы

Рекомендуемые артефакты:

- `manifest.jsonl`: таймкоды (start/end), итоговый score, диагностические подсчёты (audio_score, action_score, scene_change_score, face_presence), и путь к crop‑траектории.
- `tracks.parquet` (опционально): треки объектов по времени (x,y,w,h + confidence).
- `embeddings/*.npy` или `.pt`: эмбеддинги сегментов (если планируется rerank/повторный запуск).
- `clips/*.mp4`: итоговые клипы.

Если нужно детектировать «чёрные поля/рамки» перед кадрированием, FFmpeg имеет `cropdetect` (автоопределение области не‑чёрных пикселей/границ, параметры описаны в документации фильтров). citeturn0search5turn0search2

---

## Безопасность, приватность и оценка качества

### Приватность и локальность

Локальный-first дизайн означает:
- исходные видео не выходят за пределы машины;
- кеш/манифесты можно хранить без кадров (только числа/эмбеддинги);
- в MCP‑режиме агенту можно отдавать только метаданные, а не «сырьё».

Если интеграция делается через MCP и entity["organization","Cline","vscode agent + mcp"], документация прямо предупреждает: MCP‑серверы могут исполнять код в окружении и требуют доверия к источнику. Это должно быть отражено в модели угроз (threat model: «кто что может сделать»). citeturn15view0turn15view1turn17search1

### Метрики качества

Оценку качества удобно разделить на три слоя:

1) **Highlight quality (насколько удачно выбраны моменты)**  
- mAP (mean Average Precision, средняя точность по рангу) — типично для задач детекции/ранжирования хайлайтов.  
- Kendall/Spearman (ранговая корреляция) при наличии importance‑скор.  
- Coverage/Diversity (покрытие/разнообразие): доля разных сцен и отсутствие дублей.

Датасеты для теста: SumMe, TVSum, Mr. HiSum, QVHighlights (можно использовать saliency без текстового запроса). citeturn2search0turn1search9turn1search7turn1search12turn2search6

2) **Temporal accuracy (точные таймкоды)**  
- IoU по времени (intersection over union: пересечение/объединение интервалов) между предсказанным и референс‑интервалом.  
- Boundary error (ошибка границы): средняя абсолютная ошибка начала/конца.

3) **Framing quality (качество вертикального кадрирования)**  
- Subject coverage: доля времени, когда ключевой объект (лицо/человек/объект) полностью внутри crop.  
- Smoothness: измерение “jitter” (дёрганья) траектории crop (например L2‑скорость/ускорение окна).  
- Failure rate: % клипов, где объект потерян >N кадров подряд.

### Наборы для scene/shot detection и действий

Для SBD можно сверять результаты на известных наборах/бенчмарках, которые используются в экосистеме TransNet V2 (ClipShots, BBC Planet Earth, RAI), что отражено в README репозитория. citeturn12view0  
Для «экшена» и движения — Kinetics/AVA как источники предобучения и sanity‑check моделей действий. citeturn8search0turn8search6

---

## Варианты реализации, сравнение и CLI‑примеры

### Сравнение вариантов реализации

| Вариант | Цель | Требуемые компоненты | Плюсы | Минусы | Оценка dev‑усилий (инженерная) |
|---|---|---|---|---|---|
| Minimal / Fast | быстро и локально, приемлемо для грубой нарезки | FFmpeg; SBD (PySceneDetect); audio events (YAMNet/PANNs); простая motion‑оценка (оптический поток/разности кадров); базовый центр‑кроп или по лицу (MediaPipe) | очень быстрый старт; низкие требования к GPU; хорошо для «ярких» аудиособытий и резких экшен‑сцен | хуже на «смешно тихо»/тонких моментах; высокий риск ложных срабатываний; рефрейм часто ломается без хорошего трекинга | ~1–3 недели |
| Balanced | хороший компромисс качества/скорости | FFmpeg; SBD (TransNetV2); video temporal model (SlowFast или VideoMAE через MMAction2); audio events; детектор+трекинг (YOLOv8n/s + ByteTrack) | существенно лучше семантика «экшен»; устойчивее к шуму; рефрейм стабильнее | больше зависимостей и инженерии; нужна GPU для комфортной скорости | ~4–8 недель |
| High‑Quality | максимум качества отбора + стабильный рефрейм | всё из Balanced + reranker на видео‑фичах (fine‑tuned highlight head на Mr. HiSum/вашем домене); расширенный рефрейм (multi‑object + правила выбора «главного»); агентовый слой (MCP) | наилучшее ранжирование; возможность доменной настройки; меньше “мусорных” клипов | требует данных/обучения; больше инфраструктуры; сложнее отладка | ~10–16 недель |

Источники для базовых библиотек/модулей: PySceneDetect (детекторы), TransNetV2 (F1/бенчмарки и inference), Ultralytics YOLO (скорость/размеры/варианты), ByteTrack (tracking), AudioSet/YAMNet/PANNs (аудио‑события), MMAction2/PyTorchVideo (видеомодели). citeturn0search14turn12view0turn13view1turn4search2turn8search3turn5search4turn3search0turn3search1

### Таблица ресурсов (ориентиры)

| Вариант | CPU (типично) | GPU (желательно) | VRAM (типично) | Скорость анализа (ориентир) | Кеш (типично) |
|---|---|---|---|---|---|
| Minimal / Fast | 4–8 потоков достаточно | необязателен | 0–4 GB | близко к real‑time при низком FPS анализа; экспорт зависит от кодека | низкий (манифест + аудиоскоры) |
| Balanced | 8–16 потоков полезно | рекомендуется | 6–12 GB | 0.3–1.0× real‑time в зависимости от видеомодели и батча | средний (эмбеддинги сегментов) |
| High‑Quality | 16+ потоков + быстрый диск | да | 12–24 GB | 0.2–0.8× real‑time; обучение отдельно | высокий (эмбеддинги + треки) |

Примечание: производительность сильно определяется декодированием, поэтому NVDEC/NVENC‑путь может быть критичен на больших объёмах; NVIDIA описывает аппаратный decode NVDEC и поддержку кодеков на Windows/Linux. citeturn16search2turn16search6turn16search19

### Рекомендуемые пресеты разрешений и аспектов

Базовые пресеты экспорта (все 9:16):
- `vertical_fhd`: 1080×1920 (универсальный «дефолт» для большинства вертикальных платформ; также фигурирует в Google Ads вертикальных спецификациях). citeturn7search4  
- `vertical_hd`: 720×1280 (экономия размера и скорости кодирования; полезно для слабого железа/быстрого прогона).  
- `vertical_min_tiktok_ads`: 540×960 как нижняя граница для вертикальных требований в TikTok Ads справке. citeturn6search1

Стратегии заполнения кадра:
- `crop_reframe` (предпочтительно): обрезка до 9:16 с трекингом объекта.
- `pad_letterbox` (как fallback): добавить поля вместо обрезки, когда рефрейм ненадёжен.

### CLI‑примеры (концептуальный интерфейс)

```bash
# 1) Быстрый анализ папки, сохранить манифест и кеш
autoclip scan \
  --input "/data/in" \
  --output "/data/out" \
  --preset vertical_fhd \
  --variant balanced \
  --min-clip 10 --max-clip 45 \
  --topk 20 \
  --cache "/data/cache"

# 2) Экспорт только топ-12 клипов, без дополнительных эффектов
autoclip export \
  --manifest "/data/out/manifest.jsonl" \
  --select "rank<=12" \
  --encode h264_aac \
  --reframe crop_reframe

# 3) Пакетный прогон по маске файлов
autoclip scan --glob "/data/in/**/*.mp4" --preset vertical_fhd --variant fast

# 4) Сухой прогон (ничего не резать), только отчёт по таймкодам
autoclip scan --input "/data/in/video.mp4" --dry-run --report "/data/out/report.md"
```

### MCP‑режим для Cline (пример набора “tools”)

Идея: поднять локальный MCP‑сервер, который предоставляет 3 инструмента: `scan`, `rank`, `export`. MCP использует JSON‑RPC 2.0 и стандартные транспорты (stdio/streamable HTTP). citeturn17search1turn17search7turn17search11turn15view0

```bash
# Локальный MCP-сервер (stdio или http)
autoclip-mcp serve --transport stdio

# или если нужен HTTP endpoint
autoclip-mcp serve --transport http --host 127.0.0.1 --port 3899
```

---

## Готовые промпты для downstream AI‑агентов

Ниже — заготовки промптов, которые можно скормить «другому AI», чтобы он: (а) проектировал реализацию, (б) генерировал конфиги/код, (в) делал QA. Формат намеренно требует структурированный вывод (JSON), чтобы дальше это было машинно проверяемо.

### Prompt: Архитектор конвейера

```text
ROLE: Senior ML/Video Systems Architect.

TASK:
Design a local-first automatic short-form clipping system.
Hard constraints:
- Must detect funny/action moments using audio+video OR video-only (not just audio peaks or transcripts).
- Must output correct aspect ratio/resolution presets (9:16) and include auto-reframing (positioning).
- Must support batch local processing and a CLI.
- Must optionally support a client-server mode as an MCP server for Cline-compatible agents.
- Must NOT add subtitles, effects, filters, or other post-processing (only clip + reframe + encode).

DELIVERABLE:
Return a SINGLE JSON object with:
- "pipelines": {fast, balanced, high_quality} each with ordered stages, inputs/outputs, caching
- "models": per stage (video, audio, detection, tracking), open-source preferred, with fallback
- "data": training/fine-tune plan for highlight scoring, including datasets and labeling strategy
- "performance": rough CPU/GPU estimates and bottlenecks
- "security": privacy & threat model, especially for MCP mode
- "cli": commands and flags, file formats (manifest schema)
- "tests": evaluation metrics and test datasets
No extra commentary outside JSON.
```

### Prompt: Агент отбора клипов по манифесту

```text
ROLE: Clip-Ranker Agent.

INPUT:
You receive a manifest.jsonl-like list where each item has:
start, end, total_score, audio_events, action_score, scene_id, face_presence, reframe_quality, duplicate_group_id.

GOAL:
Select N clips that maximize (1) perceived fun/action, (2) diversity of scenes, (3) reframing reliability.

RULES:
- Avoid near-duplicates (same duplicate_group_id) unless explicitly needed.
- Penalize clips with low reframe_quality or missing subject.
- Prefer clips with combined evidence: action_score + audio_events OR (video-only strong action_score).
- Output must be machine-readable JSON.

OUTPUT:
JSON with:
- selected: [{start,end,reason,confidence}]
- rejected_summary: {top_reasons: [...]}
- risk_flags: [...]
```

### Prompt: QA агент экспорта

```text
ROLE: Video Export QA Agent.

INPUT:
A list of exported files and their metadata (resolution, fps, duration, audio present, aspect ratio).

CHECKS:
- All outputs are 9:16 presets (1080x1920 or 720x1280 etc) exactly.
- No subtitles/effects overlays were introduced.
- Audio track exists and is synchronized.
- No severe black borders unless padding mode was requested.
- Filenames and manifest entries match.

OUTPUT:
Return JSON:
- pass: boolean
- failures: [...]
- warnings: [...]
- suggested_fixes: [...]
```

---

## Первичные источники для чтения и реализации

Медиастек и обработка:
- entity["organization","FFmpeg","multimedia framework"]: фильтры (включая `cropdetect`) и общая трансформационная база. citeturn0search5turn6search7  
- entity["organization","PyAV","python ffmpeg bindings"] и Decord: удобный доступ к кадрам/батчам и аппаратным декодерам. citeturn16search0turn16search1  
- NVIDIA Video Codec SDK / NVDEC: аппаратный decode/encode возможности. citeturn16search2turn16search6

Shot boundary detection:
- entity["organization","PySceneDetect","python shot boundary detection"] документация по алгоритмам детекции. citeturn0search14turn0search1  
- entity["organization","TransNet V2","shot transition detection model"]: репозиторий + paper (SBD) и бенчмарки. citeturn12view0turn4search1

Видео‑модели:
- SlowFast paper (двухскоростной путь для движения/семантики). citeturn3search6  
- VideoMAE paper (masked autoencoders для видео). citeturn3search7turn11search14  
- entity["organization","OpenMMLab","open source cv toolkit"] MMAction2 toolbox; entity["organization","PyTorchVideo","video deep learning library"]. citeturn3search0turn3search1

Аудио‑события:
- AudioSet paper (онтология и корпус аудиособытий). citeturn8search3turn8search11  
- PANNs (предобученные аудио‑модели на AudioSet). citeturn5search4turn5search18  
- YAMNet tutorial (AudioSet‑классы). citeturn5search23  
- Ограничения открытости AudioSet (важно для лицензий/репликации). citeturn8search15

Хайлайты/суммаризация (для обучения и метрик):
- SumMe (Creating Summaries from User Videos). citeturn2search0turn2search8  
- TVSum dataset/paper. citeturn1search9turn1search5  
- Mr. HiSum (YouTube “Most replayed” как прокси‑разметка). citeturn1search7turn2search10  
- PHD‑GIFs / PHD2 (персонализированные хайлайты). citeturn2search3turn2search7

Интеграция с агентами (Cline/MCP):
- entity["company","Anthropic","ai company"]: введение в MCP (как открытый стандарт соединений инструментов/данных). citeturn17search9  
- MCP specification (JSON‑RPC 2.0; транспорты). citeturn17search1turn17search7turn17search11  
- Документация entity["organization","Cline","vscode agent + mcp"] по подключению MCP‑серверов и предупреждениям безопасности. citeturn15view0turn15view1turn17search0