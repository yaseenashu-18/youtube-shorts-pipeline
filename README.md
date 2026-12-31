# YouTube-to-Shorts Pipeline

One modular workflow that turns a long YouTube video (or a local file) into
finished 1080×1920 Shorts/Reels: best moments selected, voice cleaned,
dead air removed, word-by-word karaoke captions, loudness normalised.

Only clip videos you own or have permission to reuse. Automated clipping does
not transfer copyright, and reused-content rules still apply on YouTube.

## Architecture

| Stage | Tool | Fallback if missing |
|---|---|---|
| 1. Ingest | yt-dlp (best MP4 + best audio, merged) | `--input` local file |
| 2. Audio polish | FFmpeg 44.1kHz WAV → Demucs `--two-stems=vocals` → resemble-enhance | FFmpeg denoise/EQ/compression chain |
| 3. Transcribe | whisperX large-v3 (faster-whisper + wav2vec2 alignment + pyannote diarization) | `--transcript-json` |
| 4. Smart cut | OpenShorts-style highlight scoring, PySceneDetect cut snapping, FFmpeg cut with explicit `-map 0:v:0 -map 1:a:0` vocal mux, auto-editor `--margin 0.15s` | Manual `--start/--end`, FFmpeg silence removal |
| 5. Render | FFmpeg 9:16 (face-aware crop / blur / fit) + ASS karaoke captions + `-14 LUFS` loudnorm, optional transparent Manim overlay | Remotion / HyperFrames project generated for custom motion graphics |
| 6. Polish | `opencut/` bundle: tight intermediate + final MP4 + SRT | — |

OpenMontage-style assembly is `--assemble` (concatenates finished clips) plus
the `manifest.json` every run writes, which an OpenMontage/OpenCut workflow can
consume. OpenShorts is the reference architecture for the highlight scorer in
`shorts_pipeline/highlight.py` (hook, question, numbers, emotion, pace,
complete-thought scoring with a score + hook + reason per clip).

One deliberate correction to the naive stage order: captions are timed
**after** dead-air removal by re-transcribing the short tightened clip.
Captioning first and cutting silence second makes every word drift.

## Setup

```bash
./setup.sh          # core: yt-dlp, auto-editor, PySceneDetect, OpenCV
./setup.sh --gpu    # + Demucs, resemble-enhance, whisperX, Manim (CUDA recommended)
source .venv/bin/activate
python pipeline.py --check
```

FFmpeg must be installed system-wide. Diarization needs a Hugging Face token
with the pyannote model terms accepted:

```bash
export HF_TOKEN=hf_...
```

Heavy stages (Demucs, resemble-enhance, whisperX large-v3) want an NVIDIA
CUDA GPU. On CPU they still run, but a long video will take a long time; use
`--whisper-model medium` or `--skip-demucs --skip-enhance` for CPU runs.
Every missing heavy tool degrades to a real fallback and logs a warning —
nothing silently produces a broken file.

## Usage

```bash
# Auto-find the 5 best moments in a YouTube video
python pipeline.py --url "https://www.youtube.com/watch?v=VIDEO_ID" --auto-clips 5

# One exact clip from a local recording, blur layout for screen content
python pipeline.py --input talk.mp4 --start 12:30 --end 13:18 \
  --layout blur --title "The mistake everyone makes"

# Several hand-picked clips (see examples/clips.json)
python pipeline.py --input talk.mp4 --clips-json examples/clips.json --assemble

# Keep the music bed quietly under the cleaned voice
python pipeline.py --url "..." --audio-mode vocals+bed

# Generate a Remotion / HyperFrames project for custom motion graphics
python pipeline.py --input talk.mp4 --start 0 --end 45 --renderer remotion
python pipeline.py --input talk.mp4 --start 0 --end 45 --renderer hyperframes

# Transparent Manim chart overlay composited into the render
python pipeline.py --input talk.mp4 --start 0 --end 45 \
  --manim-scene templates/manim/chart_overlay.py:GrowthChart
```

Useful flags: `--caption-style karaoke|clean|bold-yellow`, `--layout
crop|blur|fit`, `--language hi`, `--device cuda|cpu`, `--margin 0.15`,
`--skip-auto-editor`, `--no-captions`, `--dry-run`, `--verbose`.
Full list: `python pipeline.py --help`.

## Output

```text
output/<job-name>/
  ingest/      downloaded source + info JSON
  audio/       44.1kHz WAV, Demucs stems, enhanced vocals
  transcript/  whisperX JSON (full video + per-clip)
  clips/       raw cut, tightened cut, .ass/.srt captions, word timings
  overlays/    Manim transparent renders
  final/       finished 1080x1920 H.264/AAC Shorts (+ assembled.mp4)
  opencut/     drop-in bundle for manual polish in OpenCut
  manifest.json  clips, scores, hooks, reasons, paths, warnings
  remotion/ | hyperframes/   generated project when that renderer is chosen
```

## Code layout

```text
pipeline.py                  entry point
shorts_pipeline/cli.py       orchestrator + CLI
shorts_pipeline/stages.py    yt-dlp, Demucs, resemble-enhance, whisperX,
                             PySceneDetect, auto-editor, face focus
shorts_pipeline/highlight.py OpenShorts-style highlight scoring
shorts_pipeline/captions.py  whisperX parsing, ASS karaoke + SRT writers
shorts_pipeline/render.py    cut+mux, 9:16 render, Manim overlay, assembly
templates/remotion/          ShortsCaptions.tsx (whisperX JSON -> captions)
templates/hyperframes/       HTML/CSS caption composition
templates/manim/             transparent chart overlay example
tests/                       unit tests (python -m pytest tests -q)
```

## Quality notes

- Export is H.264 High profile, CRF 16, max 16 Mbps, AAC 192k, faststart —
  comfortably above what Shorts/Reels re-encode from.
- Audio is loudness-normalised to −14 LUFS, the Shorts/Reels target.
- `--audio-mode vocals` removes music entirely. For gaming, music or
  atmosphere clips use `vocals+bed` or `mix`, or Demucs will strip the point
  of the clip.
- Face-aware crop uses the median face position. Two-person podcasts usually
  look better with `--layout blur` than a hard centre crop.
- Check the first render of any new source type before batching: caption
  timing, crop position and vocal enhancement artefacts are source-dependent.

## Hinglish captions, FX, LLM hooks, Colab T4

Captions are **Latin script only** by default. Hindi speech is transliterated
to readable Hinglish (`Hum Beast Games ke set pe aa gaye`) with word timestamps
preserved — never Devanagari:

```bash
python pipeline.py --url "..." --auto-clips 3 \
  --caption-script hinglish \   # or english
  --fx on \                     # hook pop-in, punch-in zoom, progress bar, whoosh/pop SFX
  --llm gemini \                # or ollama (--ollama-model gemma4) or none
  --subtitle-mask on --crop-offset-y -0.25   # hide source burned-in subtitles
```

- `--llm gemini` reads `GEMINI_API_KEY` from the environment, a local `.env`
  (see `.env.example`, never commit it), or Colab Secrets. `--llm ollama`
  calls a local Ollama at `http://localhost:11434`. The LLM re-scores a
  candidate pool for Hinglish viral Shorts (hook, payoff, pacing,
  humor/emotion, standalone context), writes punchy Latin-script hook titles,
  and transliterates captions naturally. Any LLM failure falls back to the
  heuristic scorer + local transliteration — a render never breaks on a key.
- Face framing uses MediaPipe face tracking when installed
  (`requirements-gpu.txt`), then OpenCV Haar, then centre crop.
- **Free T4 GPU:** open `colab_runner.ipynb` in Google Colab, set the runtime
  to T4 GPU, add `GEMINI_API_KEY` in Colab Secrets, paste a URL, run all —
  it clones this repo, runs `./setup.sh --gpu` (Demucs, resemble-enhance,
  whisperX large-v3, Manim), renders, and downloads a zip of `opencut/`
  (MP4s + SRTs) with `manifest.json`.

With `--fx on` every clip also gets an **opening effect** (white flash-in,
punch-in zoom that settles, colour grade + vignette + sharpen, pop-in hook
banner, whoosh) and a **closing effect** (outro whoosh, pop-in end-card text
via `--outro-text "Follow for more"`, fade to black with audio fade-out).
Set `--outro-text ""` to disable the end card, or `--fx off` for a clean render.

## Caption presets and editor controls

34 one-tap caption presets (`--preset`), each a full look — font (bundled
OFL Google Fonts in `fonts/`), case, colours, outline or card, words at a
time, spoken-word marking (colour / pill / pop) and entrance:

`lit-word` (lowercase, spoken word yellow), `marquee` (serif capitals, gold),
`scribble` (marker), `night-card` (dark card, pink), `hype` (Anton capitals,
yellow pill), `karaoke`, `crisp`, `read-along`, `marker`, `highlight`,
`candy`, `bubble`, `boxed`, `typewriter`, `lesson`, `billboard` and `punch`
(one huge word), `jelly`, `tabloid`, `breaking`, `dark-card`, `late-night`,
`lyric-video`, `neon`, `afterglow`, `glow`, `pink-overload`, `handwritten`,
`quiet`, `clean`, `minimal`, `thunder`, `level-up`, `bold-yellow`.

Editor-style overrides on any preset: `--caption-font`, `--caption-color`,
`--highlight-color` (#RRGGBB), `--words-per-caption`, `--caption-margin`
(position). Output controls: `--aspect 9:16|1:1|16:9`, `--music file`
(looped low under dialogue, `--music-volume`), `--logo file` (top-right
watermark), `--speed 1.1`, `--transition punch|whip|glitch|fade|none`.
Every clip also gets a `virality_score` (0-100) and a ready-to-post
`description` in `manifest.json` plus a `_description.txt` in `opencut/`.

## Local Ollama models (no paid API)

This VM (7.8GB RAM): pull the smallest Gemma 4 and alias it as `gemma4`:

```bash
ollama pull gemma4:e2b-it-qat && ollama cp gemma4:e2b-it-qat gemma4
python pipeline.py --url "..." --auto-clips 3 --llm ollama --ollama-model gemma4
python pipeline.py --generate-script "how churn prediction works" \
  --llm ollama --ollama-model gemma4
```

`--generate-script` writes `script.json`: hook, timed spoken lines
(Hinglish Latin), visual directions, CTA and post description.
On Colab T4 (16GB VRAM) `gemma4:e4b` fits; the notebook has an Ollama cell.
27-30B models (qwen3.8, nemotron-3.5-lightning) need 24-32GB machines.

## Google Flow hero Shorts (scripts/flow_short.py)

Topic -> storyboard pack -> Flow clips -> assembled Short:

```bash
python scripts/flow_short.py storyboard \
  --topic "What if a train had to flap its wings to fly?" \
  --llm none --out ~/workspace/your_files/flow-short-test
# In Flow (sign in with your Google account): Veo 3.1 Lite, 9:16 portrait,
# paste each scene prompt from prompts.md, download scene1.mp4..scene5.mp4
python scripts/flow_short.py assemble \
  --storyboard ~/workspace/your_files/flow-short-test/storyboard.json \
  --clips <folder-with-scene-clips> --out ~/workspace/your_files/flow-short-test
```

Credit math: Veo 3.1 Lite = 10 credits per 8s clip; free tier = 50
credits/day, so one 5-scene (40s) hero Short per day. Retake strategy:
generate 4 scenes, keep 10 credits for one retake, then spend the last
scene credit. Free-tier generation can be blocked at peak hours - run
off-peak. Assembly adds TTS voiceover (or `--keep-clip-audio` for Veo
native dialogue), hype captions, music bed, loudnorm -14 LUFS, thumbnail.
`--placeholder` proves assembly with labelled local test clips.

### Daily production plan (hybrid)

- **Track A - Flow hero (1/day):** best quality, storyline consistency via
  start-frame ingredient + style/character lock in every prompt.
- **Track B - open-source volume (unlimited):** `scripts/produce_shorts.py`
  originals + `pipeline.py` clipping of own videos; Ollama Gemma4 for
  scripts/hooks/descriptions, Kokoro/TTS voice, 34 caption presets.
  Cadence: 1 hero + 2-3 Track B Shorts/day; Track B tests topics cheaply
  before spending Flow credits on them.
