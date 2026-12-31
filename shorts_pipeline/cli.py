from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
from pathlib import Path

from . import __version__
from . import llm as llm_pass
from .presets import preset_names
from .captions import (Word, clip_words, remap_words, to_latin_words,
                       transliterate_word, words_from_whisperx,
                       words_from_youtube_json3, words_to_json, write_ass, write_srt)
from .highlight import find_highlights
from .render import concat_clips, cut_and_mux, render_manim_overlay, render_vertical
from .stages import (demucs_vocals, download_auto_captions, enhance_vocals,
                     extract_wav, face_focus_x, ingest_url, keep_ranges,
                     remove_dead_air, scene_cuts, snap_to_scene,
                     transcribe_faster_whisper, transcribe_whisperx)
from .utils import (Clip, PipelineError, ensure_dirs, media_duration, parse_time,
                    python_module_available, read_json, slugify, tool_command,
                    which, write_json)

LOG = logging.getLogger("shorts_pipeline")
ROOT = Path(__file__).resolve().parent.parent


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pipeline.py",
        description="YouTube / local video -> quality 9:16 Shorts with karaoke captions.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--check", action="store_true", help="Report installed tools and exit")
    p.add_argument("--generate-script", metavar="TOPIC",
                   help="Generate an original Shorts script (hook, timed lines, "
                        "visuals, CTA) with --llm and exit")
    p.add_argument("--script-seconds", type=int, default=45)
    p.add_argument("--script-style", default="hinglish explainer")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--url", help="YouTube URL (only download content you own or may use)")
    src.add_argument("--input", type=Path, help="Local video file")
    p.add_argument("--start", help="Clip start: seconds, MM:SS or HH:MM:SS")
    p.add_argument("--end", help="Clip end: seconds, MM:SS or HH:MM:SS")
    p.add_argument("--clips-json", type=Path,
                   help='JSON list: [{"start": 12, "end": 48, "title": "...", "hook": "..."}]')
    p.add_argument("--auto-clips", type=int, default=5,
                   help="Highlights to auto-select when no start/end is given (default 5)")
    p.add_argument("--min-clip", type=float, default=18)
    p.add_argument("--max-clip", type=float, default=58)
    p.add_argument("--renderer", choices=["ffmpeg", "remotion", "hyperframes"],
                   default="ffmpeg",
                   help="ffmpeg renders now; remotion/hyperframes generate that project "
                        "and render with it when installed, else fall back to ffmpeg")
    p.add_argument("--strict-renderer", action="store_true",
                   help="Fail instead of falling back if the chosen renderer is missing")
    p.add_argument("--output-dir", type=Path, default=ROOT / "output")
    p.add_argument("--job-name", help="Output folder name (default: video title)")
    p.add_argument("--title", default="", help="Hook/title burned into the first seconds")
    p.add_argument("--layout", choices=["crop", "blur", "fit"], default="crop")
    p.add_argument("--preset", "--caption-style", dest="preset",
                   choices=preset_names(), default="lit-word",
                   help="Caption preset look (lit-word, marquee, scribble, "
                        "night-card, hype, karaoke, billboard, neon, ...)")
    p.add_argument("--caption-font", default="",
                   help="Override preset font (Color/Font tab)")
    p.add_argument("--caption-color", default="",
                   help="Override caption colour, #RRGGBB")
    p.add_argument("--highlight-color", default="",
                   help="Override spoken-word colour, #RRGGBB")
    p.add_argument("--words-per-caption", type=int, default=0,
                   help="Override words shown at a time (Layout tab)")
    p.add_argument("--caption-margin", type=int, default=0,
                   help="Override caption distance from bottom, px")
    p.add_argument("--aspect", choices=["9:16", "1:1", "16:9"], default="9:16")
    p.add_argument("--music", type=Path, help="Background music file, looped low under dialogue")
    p.add_argument("--music-volume", type=float, default=0.12)
    p.add_argument("--logo", type=Path, help="Logo/watermark PNG, top-right")
    p.add_argument("--speed", type=float, default=1.0, help="Clip speed, e.g. 1.1")
    p.add_argument("--transition", choices=["punch", "whip", "glitch", "fade", "none"],
                   default="punch", help="Opening scene transition (Effects tab)")
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--loudness", type=float, default=-14.0, help="Target LUFS (Shorts: -14)")
    p.add_argument("--audio-mode", choices=["vocals", "vocals+bed", "mix"],
                   default="vocals",
                   help="vocals = enhanced voice only; vocals+bed = voice + quiet music bed; "
                        "mix = original audio")
    p.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    p.add_argument("--whisper-model", default="large-v3")
    p.add_argument("--language", help="Language code, e.g. en, hi, te (default: auto-detect)")
    p.add_argument("--transcript-json", type=Path,
                   help="Existing whisperX JSON; skips transcription")
    p.add_argument("--skip-demucs", action="store_true")
    p.add_argument("--skip-enhance", action="store_true")
    p.add_argument("--skip-diarize", action="store_true")
    p.add_argument("--skip-auto-editor", action="store_true",
                   help="Keep dead air (captions then reuse the full transcript)")
    p.add_argument("--skip-scene-detect", action="store_true")
    p.add_argument("--skip-transcribe", action="store_true")
    p.add_argument("--margin", type=float, default=0.15, help="auto-editor margin seconds")
    p.add_argument("--manim-scene", help="Manim overlay as path/to/scene.py:SceneName")
    p.add_argument("--assemble", action="store_true",
                   help="Also concatenate all finished clips into one MP4")
    p.add_argument("--max-height", type=int, default=0,
                   help="Cap ingest resolution height, e.g. 1440 (0 = highest available)")
    p.add_argument("--caption-languages", default="en-orig,hi-orig,en,hi",
                   help="YouTube auto-caption languages to try if whisperX is missing")
    p.add_argument("--caption-script", choices=["hinglish", "english"],
                   default="hinglish",
                   help="Latin-script captions only: Hinglish transliteration "
                        "(default) or English; Devanagari is never burned in")
    p.add_argument("--fx", choices=["on", "off"], default="on",
                   help="Motion polish: hook pop-in, punch-in zoom, progress "
                        "bar, whoosh/pop SFX under dialogue")
    p.add_argument("--outro-text", default="Follow for more",
                   help="Closing end-card text shown with --fx on "
                        "(empty string disables it)")
    p.add_argument("--crop-offset-y", type=float, default=0.0,
                   help="Shift vertical crop up/down (-0.5..0.5); negative "
                        "moves framing up, away from burned-in subtitles")
    p.add_argument("--subtitle-mask", choices=["on", "off"], default="off",
                   help="Black out the bottom strip where source burned-in "
                        "subtitles sit")
    p.add_argument("--llm", choices=["gemini", "ollama", "none"], default="none",
                   help="LLM pass for clip scoring, hook titles and Hinglish "
                        "transliteration (gemini: GEMINI_API_KEY env/.env/"
                        "Colab Secrets; ollama: localhost:11434)")
    p.add_argument("--gemini-model", default=llm_pass.DEFAULT_GEMINI_MODEL)
    p.add_argument("--ollama-model", default=llm_pass.DEFAULT_OLLAMA_MODEL)
    p.add_argument("--resume", action="store_true",
                   help="Reuse existing intermediate clips from a previous run")
    p.add_argument("--dry-run", action="store_true", help="Print commands without running them")
    p.add_argument("--verbose", action="store_true")
    return p


def doctor() -> int:
    checks = [
        ("ffmpeg", which("ffmpeg")), ("ffprobe", which("ffprobe")),
        ("yt-dlp", (tool_command(["yt-dlp"], "yt_dlp") or [None])[0]),
        ("demucs (GPU recommended)", (tool_command(["demucs"], "demucs") or [None])[0]),
        ("resemble-enhance (GPU recommended)",
         (tool_command(["resemble-enhance", "resemble_enhance"]) or [None])[0]),
        ("whisperX (GPU recommended)", (tool_command(["whisperx"], "whisperx") or [None])[0]),
        ("auto-editor", (tool_command(["auto-editor"], "auto_editor") or [None])[0]),
        ("PySceneDetect", "python module" if python_module_available("scenedetect") else None),
        ("OpenCV face crop", "python module" if python_module_available("cv2") else None),
        ("MediaPipe face tracking",
         "python module" if python_module_available("mediapipe") else None),
        ("GEMINI_API_KEY for --llm gemini",
         "set" if os.environ.get("GEMINI_API_KEY") else None),
        ("Manim", (tool_command(["manim"], "manim") or [None])[0]),
        ("Node.js (Remotion/HyperFrames)", which("node")),
        ("NVIDIA GPU", which("nvidia-smi")),
        ("HF_TOKEN for diarization",
         "set" if os.environ.get("HF_TOKEN") else None),
    ]
    for name, found in checks:
        print(f"{'OK  ' if found else 'MISS'}  {name}" + (f"  ({found})" if found else ""))
    print("\nMissing heavy tools are optional: the pipeline falls back and tells you. "
          "Install with ./setup.sh (add --gpu on a CUDA machine).")
    return 0


def load_clips(args: argparse.Namespace, words, duration: float) -> list[Clip]:
    if args.clips_json:
        payload = read_json(args.clips_json)
        items = payload["clips"] if isinstance(payload, dict) else payload
        return [Clip(float(parse_time(c["start"])), float(parse_time(c["end"])),
                     c.get("title", ""), c.get("hook", ""), c.get("score"),
                     c.get("reason", "")) for c in items]
    start, end = parse_time(args.start), parse_time(args.end)
    if start is not None or end is not None:
        return [Clip(start or 0.0, end or duration, args.title, args.title)]
    if words:
        pool = args.auto_clips * 2 if args.llm != "none" else args.auto_clips
        found = find_highlights(words, count=pool,
                                min_seconds=args.min_clip, max_seconds=args.max_clip)
        if found and args.llm != "none":
            candidates = [{
                "index": i, "start": c.start, "end": c.end,
                "transcript": " ".join(w.text for w in words
                                        if c.start <= w.start < c.end),
            } for i, c in enumerate(found)]
            scored = llm_pass.score_clips(
                candidates, provider=args.llm, gemini_model=args.gemini_model,
                ollama_model=args.ollama_model)
            if scored:
                by_index = {int(r["index"]): r for r in scored
                            if str(r["index"]).isdigit()}
                ranked = []
                for i, clip in enumerate(found):
                    r = by_index.get(i)
                    if r:
                        hook = " ".join(transliterate_word(w)
                                        for w in str(r["hook"]).split())
                        ranked.append(Clip(clip.start, clip.end, hook, hook,
                                           float(r.get("score", 0)),
                                           f"LLM: {r.get('reason', '')}"))
                    else:
                        ranked.append(clip)
                ranked.sort(key=lambda c: c.score or 0, reverse=True)
                found = ranked[:args.auto_clips]
                LOG.info("LLM (%s) re-scored highlights and wrote hook titles.",
                         args.llm)
            else:
                found = found[:args.auto_clips]
        if found:
            LOG.info("Auto-selected %d highlight clip(s)", len(found))
            return found
        LOG.warning("No highlight windows found; using the opening segment.")
    return [Clip(0.0, min(duration, args.max_clip), args.title, args.title)]


def renderer_project(args, job: Path, clip_index: int, tight: Path, words,
                     hook: str) -> Path | None:
    """Write Remotion/HyperFrames inputs; render externally only if installed."""
    props = {
        "videoSrc": str(tight.resolve()), "hook": hook, "fps": args.fps,
        "width": 1080, "height": 1920, "words": words_to_json(words),
    }
    if args.renderer == "remotion":
        dest = job / "remotion"
        if not dest.exists():
            shutil.copytree(ROOT / "templates" / "remotion", dest)
        write_json(dest / "public" / f"clip{clip_index:02d}-props.json", props)
        LOG.info("Remotion project ready at %s (npm install && npm run render)", dest)
        return dest
    if args.renderer == "hyperframes":
        dest = job / "hyperframes"
        if not dest.exists():
            shutil.copytree(ROOT / "templates" / "hyperframes", dest)
        write_json(dest / f"clip{clip_index:02d}-props.json", props)
        LOG.info("HyperFrames project ready at %s (npx hyperframes preview)", dest)
        return dest
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(message)s")
    if args.check:
        return doctor()
    if args.generate_script:
        script = llm_pass.generate_script(
            args.generate_script, provider=args.llm, seconds=args.script_seconds,
            style=args.script_style, gemini_model=args.gemini_model,
            ollama_model=args.ollama_model)
        if not script:
            print("error: script generation failed (check --llm provider is running)",
                  file=sys.stderr)
            return 1
        out = Path("script.json")
        write_json(out, script)
        print(json.dumps(script, indent=2, ensure_ascii=False))
        print(f"\nSaved to {out.resolve()}")
        return 0
    if not args.url and not args.input:
        build_parser().print_usage(sys.stderr)
        print("error: pass --url or --input (or --check)", file=sys.stderr)
        return 2
    if not which("ffmpeg") or not which("ffprobe"):
        print("error: ffmpeg/ffprobe are required. Install FFmpeg first.", file=sys.stderr)
        return 2

    try:
        job_name = slugify(args.job_name or (args.input.stem if args.input else "youtube-video"))
        job = args.output_dir / job_name
        dirs = {name: job / name for name in
                ["ingest", "audio", "transcript", "clips", "overlays", "final", "opencut", "temp"]}
        ensure_dirs(dirs.values())
        manifest: dict = {"job": job_name, "renderer": args.renderer, "clips": [],
                          "warnings": []}

        # Stage 1 - ingest
        if args.url:
            video = ingest_url(args.url, dirs["ingest"], max_height=args.max_height,
                           dry_run=args.dry_run)
            manifest["source_url"] = args.url
        else:
            if not args.input.exists():
                raise PipelineError(f"Input file not found: {args.input}")
            video = args.input.resolve()
        manifest["source_video"] = str(video)
        duration = media_duration(video) if not args.dry_run else 0.0
        LOG.info("Source: %s (%.1fs)", video.name, duration)

        # Stage 2 - audio polish
        raw_wav = extract_wav(video, dirs["audio"] / "source_44k.wav", dry_run=args.dry_run)
        vocals, bed = (raw_wav, None) if args.skip_demucs or args.audio_mode == "mix" \
            else demucs_vocals(raw_wav, dirs["audio"], device=args.device,
                               dry_run=args.dry_run)
        if not args.skip_enhance and args.audio_mode != "mix":
            vocals = enhance_vocals(vocals, dirs["audio"], dry_run=args.dry_run)
        manifest["audio"] = {"vocals": str(vocals), "bed": str(bed) if bed else None}

        # Stage 3 - transcribe + diarize (full video, for highlight selection)
        words = []
        manifest["stages"] = {
            "ingest": "yt-dlp native" if args.url else "local file",
            "demucs": "skipped" if args.skip_demucs else
                      ("native" if tool_command(["demucs"], "demucs") else "fallback: original mix"),
            "enhance": "skipped" if args.skip_enhance else
                       ("resemble-enhance native" if tool_command(["resemble-enhance", "resemble_enhance"])
                        else "fallback: FFmpeg denoise/EQ/compression"),
            "scene_detect": "skipped" if args.skip_scene_detect else
                            ("PySceneDetect native" if python_module_available("scenedetect")
                             else "fallback: FFmpeg scene filter"),
            "auto_editor": "skipped" if args.skip_auto_editor else
                           ("native" if tool_command(["auto-editor"], "auto_editor")
                            else "fallback: FFmpeg silence removal"),
            "face_crop": "MediaPipe native" if python_module_available("mediapipe")
                         else ("OpenCV native" if python_module_available("cv2")
                               else "fallback: centre crop"),
            "renderer": args.renderer,
            "caption_script": args.caption_script,
            "fx": args.fx,
            "llm": args.llm,
        }
        if args.transcript_json:
            words = words_from_whisperx(read_json(args.transcript_json))
            manifest["stages"]["transcribe"] = "supplied transcript JSON"
        elif not args.skip_transcribe and tool_command(["whisperx"], "whisperx"):
            transcript = transcribe_whisperx(
                vocals, dirs["transcript"], model=args.whisper_model, device=args.device,
                language=args.language, diarize=not args.skip_diarize,
                dry_run=args.dry_run)
            if not args.dry_run:
                words = words_from_whisperx(read_json(transcript))
            manifest["transcript"] = str(transcript)
            manifest["stages"]["transcribe"] = "whisperX native"
        elif not args.skip_transcribe and args.url:
            captions_file = download_auto_captions(
                args.url, dirs["transcript"], languages=args.caption_languages)
            if captions_file:
                words = words_from_youtube_json3(read_json(captions_file))
                manifest["transcript"] = str(captions_file)
                manifest["stages"]["transcribe"] = "fallback: YouTube auto-captions (json3)"
            else:
                transcript = transcribe_faster_whisper(
                    vocals, dirs["transcript"], language=args.language)
                words = words_from_whisperx(read_json(transcript))
                manifest["transcript"] = str(transcript)
                manifest["stages"]["transcribe"] = "fallback: faster-whisper CPU"
        elif not args.skip_transcribe:
            transcript = transcribe_faster_whisper(
                vocals, dirs["transcript"], language=args.language)
            words = words_from_whisperx(read_json(transcript))
            manifest["transcript"] = str(transcript)
            manifest["stages"]["transcribe"] = "fallback: faster-whisper CPU"
        LOG.info("Transcript words: %d", len(words))

        # Stage 4 - smart cut selection
        clips = load_clips(args, words, duration)
        cuts = [] if args.skip_scene_detect or args.dry_run else scene_cuts(video)
        if cuts:
            clips = [Clip(snap_to_scene(c.start, cuts, direction="before"),
                          snap_to_scene(c.end, cuts, direction="after"),
                          c.title, c.hook, c.score, c.reason) for c in clips]

        overlay = None
        if args.manim_scene:
            scene_path, _, scene_name = args.manim_scene.rpartition(":")
            overlay = render_manim_overlay(Path(scene_path), scene_name,
                                           dirs["overlays"], dry_run=args.dry_run)

        aspect_w, aspect_h = {"9:16": (1080, 1920), "1:1": (1080, 1080),
                              "16:9": (1920, 1080)}[args.aspect]
        finals: list[Path] = []
        for index, clip in enumerate(clips, 1):
            label = f"clip{index:02d}-{slugify(clip.title or clip.hook or 'short')}"
            LOG.info("Clip %d/%d  %.2f-%.2fs  score=%s  %s", index, len(clips),
                     clip.start, clip.end, clip.score, clip.reason)
            use_bed = bed if args.audio_mode == "vocals+bed" else None
            raw_path = dirs["clips"] / f"{label}_raw.mp4"
            tight_path = dirs["clips"] / f"{label}_tight.mp4"
            if args.resume and tight_path.exists():
                LOG.info("Resuming: reusing %s", tight_path.name)
                raw_clip, tight = raw_path, tight_path
                ranges = keep_ranges(raw_clip, margin=args.margin) \
                    if not args.skip_auto_editor and raw_path.exists() else None
            else:
                raw_clip = cut_and_mux(video, vocals, clip, raw_path,
                                       bed=use_bed, dry_run=args.dry_run)
                tight = raw_clip
                ranges = None
                if not args.skip_auto_editor:
                    if not args.dry_run:
                        ranges = keep_ranges(raw_clip, margin=args.margin)
                    tight = remove_dead_air(raw_clip, tight_path,
                                            margin=args.margin, dry_run=args.dry_run)

            # Captions are timed against the tightened clip. Re-transcribing the
            # short clip keeps karaoke sync exact after dead-air removal.
            clip_caption_words = []
            if not args.no_captions and not args.dry_run:
                if args.skip_auto_editor or args.transcript_json or ranges:
                    clip_caption_words = clip_words(words, clip.start, clip.end)
                    if ranges:
                        clip_caption_words = remap_words(clip_caption_words, ranges)
                    elif not args.skip_auto_editor:
                        manifest["warnings"].append(
                            f"{label}: captions reused from full transcript after "
                            "dead-air removal and may drift.")
                elif not args.skip_transcribe and tool_command(["whisperx"], "whisperx"):
                    tight_wav = extract_wav(tight, dirs["temp"] / f"{label}.wav")
                    tight_json = transcribe_whisperx(
                        tight_wav, dirs["transcript"] / label, model=args.whisper_model,
                        device=args.device, language=args.language,
                        diarize=not args.skip_diarize)
                    clip_caption_words = words_from_whisperx(read_json(tight_json))
                elif not args.skip_transcribe:
                    tight_wav = extract_wav(tight, dirs["temp"] / f"{label}.wav")
                    tight_json = transcribe_faster_whisper(
                        tight_wav, dirs["transcript"] / label, language=args.language)
                    clip_caption_words = words_from_whisperx(read_json(tight_json))

            if clip_caption_words:
                latin = None
                if args.llm != "none":
                    latin = llm_pass.transliterate_words(
                        [w.text for w in clip_caption_words], provider=args.llm,
                        gemini_model=args.gemini_model,
                        ollama_model=args.ollama_model)
                if latin:
                    clip_caption_words = [
                        Word(t, w.start, w.end, w.speaker, w.score)
                        for t, w in zip(latin, clip_caption_words)]
                else:
                    clip_caption_words = to_latin_words(clip_caption_words)
            hook = args.title or clip.hook or clip.title
            hook = " ".join(transliterate_word(w) for w in hook.split())
            ass = None
            if clip_caption_words:
                ass = write_ass(clip_caption_words, dirs["clips"] / f"{label}.ass",
                                style=args.preset, hook=hook,
                                fx=args.fx == "on", outro_text=args.outro_text,
                                duration=media_duration(tight),
                                font_override=args.caption_font,
                                color_override=args.caption_color,
                                highlight_override=args.highlight_color,
                                words_per=args.words_per_caption,
                                margin_v_override=args.caption_margin,
                                width=aspect_w, height=aspect_h)
                write_srt(clip_caption_words, dirs["clips"] / f"{label}.srt")
                write_json(dirs["clips"] / f"{label}_words.json",
                           words_to_json(clip_caption_words))
            elif hook and not args.no_captions:
                ass = write_ass([], dirs["clips"] / f"{label}.ass",
                                style=args.preset, hook=hook,
                                fx=args.fx == "on", outro_text=args.outro_text,
                                duration=media_duration(tight),
                                font_override=args.caption_font,
                                color_override=args.caption_color,
                                highlight_override=args.highlight_color,
                                words_per=args.words_per_caption,
                                margin_v_override=args.caption_margin,
                                width=aspect_w, height=aspect_h)

            project = renderer_project(args, job, index, tight, clip_caption_words, hook)
            if args.renderer != "ffmpeg" and args.strict_renderer:
                raise PipelineError(
                    f"{args.renderer} project written to {project}, but automatic "
                    "rendering needs its Node dependencies installed there. "
                    "Run its render command, or drop --strict-renderer to use "
                    "the built-in FFmpeg renderer.")
            if args.renderer != "ffmpeg":
                LOG.info("Rendering final MP4 with FFmpeg; %s project kept for "
                         "custom motion graphics.", args.renderer)

            focus = face_focus_x(tight) if args.layout == "crop" and not args.dry_run else 0.5
            keyword_times = [w.start for w in clip_caption_words
                             if any(ch.isdigit() for ch in w.text)
                             or w.text.endswith("!")][:6]
            final = render_vertical(tight, ass, dirs["final"] / f"{label}.mp4",
                                    layout=args.layout, focus_x=focus, fps=args.fps,
                                    overlay=overlay, loudness=args.loudness,
                                    dry_run=args.dry_run, fx=args.fx == "on",
                                    crop_offset_y=args.crop_offset_y,
                                    subtitle_mask=args.subtitle_mask == "on",
                                    sfx_times=keyword_times,
                                    width=aspect_w, height=aspect_h,
                                    music=args.music,
                                    music_volume=args.music_volume,
                                    logo=args.logo, speed=args.speed,
                                    transition=args.transition)
            finals.append(final)

            # Stage 6 - OpenCut-ready bundle (clean intermediate + final + captions)
            if not args.dry_run:
                for item in [tight, final]:
                    shutil.copy2(item, dirs["opencut"] / item.name)
                srt = dirs["clips"] / f"{label}.srt"
                if srt.exists():
                    shutil.copy2(srt, dirs["opencut"] / srt.name)
            virality = (round(min(100.0, (clip.score or 0) * 10), 1)
                        if clip.score is not None and clip.score <= 10
                        else round(min(100.0, (clip.score or 0) * 3.2), 1))
            description = None
            if args.llm != "none":
                description = llm_pass.post_description(
                    hook, " ".join(w.text for w in clip_caption_words),
                    provider=args.llm, gemini_model=args.gemini_model,
                    ollama_model=args.ollama_model)
            description = description or (f"{hook}\n\n{clip.reason}\n"
                                          "#shorts #viral #hinglish #clips")
            if not args.dry_run:
                (dirs["opencut"] / f"{label}_description.txt").write_text(
                    description + "\n", encoding="utf-8")
            manifest["clips"].append({
                "index": index, "start": clip.start, "end": clip.end,
                "title": clip.title, "hook": hook, "score": clip.score,
                "virality_score": virality, "preset": args.preset,
                "aspect": args.aspect, "description": description,
                "reason": clip.reason, "intermediate": str(tight),
                "final": str(final), "caption_words": len(clip_caption_words),
            })

        if args.assemble and len(finals) > 1:
            assembled = concat_clips(finals, dirs["final"] / "assembled.mp4",
                                     dry_run=args.dry_run)
            manifest["assembled"] = str(assembled)
            finals.append(assembled)

        write_json(job / "manifest.json", manifest)
        print("\nDone. Final Shorts:")
        for final in finals:
            print(f"  {final}")
        print(f"OpenCut-ready files: {dirs['opencut']}")
        print(f"Manifest: {job / 'manifest.json'}")
        return 0
    except PipelineError as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
