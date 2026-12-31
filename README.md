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
