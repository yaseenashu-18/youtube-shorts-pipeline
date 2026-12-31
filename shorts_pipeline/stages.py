"""External-tool stages. Every heavy tool is optional with a real fallback."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
from pathlib import Path

from .utils import PipelineError, run, tool_command, which

LOG = logging.getLogger("shorts_pipeline")


# ---------------------------------------------------------------- ingest
def ingest_url(url: str, out_dir: Path, *, max_height: int = 0,
               dry_run: bool = False) -> Path:
    cmd = tool_command(["yt-dlp"], "yt_dlp")
    if not cmd:
        raise PipelineError(
            "yt-dlp is not installed. Run ./setup.sh, or pass a local file with --input."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    template = str(out_dir / "%(title).80s [%(id)s].%(ext)s")
    height = f"[height<={max_height}]" if max_height else ""
    run(cmd + [
        "-f", f"bv*{height}[ext=mp4]+ba[ext=m4a]/bv*{height}+ba/b{height}",
        "--merge-output-format", "mp4",
        "--write-info-json",
        "--no-playlist",
        "--restrict-filenames",
        "-o", template,
        url,
    ], dry_run=dry_run)
    videos = sorted(out_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not videos:
        raise PipelineError("yt-dlp finished but no MP4 was found in the ingest folder.")
    return videos[0]


def download_auto_captions(url: str, out_dir: Path, *,
                           languages: str = "en-orig,hi-orig,en,hi") -> Path | None:
    """YouTube auto-captions (json3) as a transcript fallback. None if absent."""
    cmd = tool_command(["yt-dlp"], "yt_dlp")
    if not cmd:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    proc = run(cmd + ["--no-playlist", "--skip-download", "--write-auto-subs",
                      "--sub-langs", languages, "--sub-format", "json3",
                      "-o", str(out_dir / "%(id)s.%(ext)s"), url],
               capture=True, check=False)
    found = sorted(out_dir.glob("*.json3"), key=lambda p: p.stat().st_mtime, reverse=True)
    for lang in languages.split(","):
        match = [f for f in found if f".{lang.strip()}." in f.name]
        if match:
            found = match
            break
    if found:
        LOG.info("Using YouTube auto-captions transcript: %s", found[0].name)
        return found[0]
    LOG.warning("No YouTube auto-captions downloaded (yt-dlp exit %s).", proc.returncode)
    return None


# ---------------------------------------------------------------- audio
def extract_wav(video: Path, wav: Path, *, sample_rate: int = 44100,
                dry_run: bool = False) -> Path:
    wav.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-i", str(video), "-vn", "-ac", "2",
         "-ar", str(sample_rate), "-c:a", "pcm_s16le", str(wav)], dry_run=dry_run)
    return wav


def demucs_vocals(wav: Path, work_dir: Path, *, device: str = "auto",
                  model: str = "htdemucs", dry_run: bool = False) -> tuple[Path, Path | None]:
    """Return (vocals.wav, no_vocals.wav). Falls back to the raw mix."""
    cmd = tool_command(["demucs"], "demucs")
    if not cmd:
        LOG.warning("Demucs not installed - using the original audio mix. "
                    "Install with ./setup.sh --gpu for vocal isolation.")
        return wav, None
    out = work_dir / "demucs"
    args = cmd + ["--two-stems=vocals", "-n", model, "-o", str(out)]
    if device in {"cuda", "cpu"}:
        args += ["-d", device]
    args.append(str(wav))
    try:
        run(args, dry_run=dry_run)
    except PipelineError as exc:
        LOG.warning("Demucs failed, continuing with original audio: %s", exc)
        return wav, None
    vocals = sorted(out.rglob("vocals.wav"))
    bed = sorted(out.rglob("no_vocals.wav"))
    if not vocals:
        LOG.warning("Demucs produced no vocals stem - using original audio.")
        return wav, None
    return vocals[0], (bed[0] if bed else None)


def enhance_vocals(wav: Path, work_dir: Path, *, dry_run: bool = False) -> Path:
    """resemble-enhance if present, else an FFmpeg speech-cleanup chain."""
    cmd = tool_command(["resemble-enhance", "resemble_enhance"])
    if cmd:
        in_dir, out_dir = work_dir / "enhance_in", work_dir / "enhance_out"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        staged = in_dir / wav.name
        if not dry_run:
            shutil.copy2(wav, staged)
        try:
            run(cmd + [str(in_dir), str(out_dir)], dry_run=dry_run)
            enhanced = out_dir / wav.name
            if dry_run or enhanced.exists():
                return enhanced
            LOG.warning("resemble-enhance produced no file - using FFmpeg cleanup.")
        except PipelineError as exc:
            LOG.warning("resemble-enhance failed, using FFmpeg cleanup: %s", exc)
    cleaned = work_dir / "vocals_clean.wav"
    # High-pass rumble, gentle FFT denoise, de-ess-ish EQ dip, compression.
    run(["ffmpeg", "-y", "-i", str(wav),
         "-af", ("highpass=f=75,afftdn=nf=-22,"
                 "equalizer=f=6500:width_type=o:width=1.2:g=-2,"
                 "acompressor=threshold=-18dB:ratio=3:attack=5:release=120"),
         "-ar", "44100", "-c:a", "pcm_s16le", str(cleaned)], dry_run=dry_run)
    return cleaned


# ---------------------------------------------------------------- transcribe
def transcribe_whisperx(wav: Path, out_dir: Path, *, model: str = "large-v3",
                        device: str = "auto", language: str | None = None,
                        diarize: bool = True, batch_size: int = 8,
                        dry_run: bool = False) -> Path:
    cmd = tool_command(["whisperx"], "whisperx")
    if not cmd:
        raise PipelineError(
            "whisperX is not installed. Run ./setup.sh --gpu, or supply an existing "
            "transcript with --transcript-json."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    resolved_device = device
    if device == "auto":
        resolved_device = "cuda" if which("nvidia-smi") else "cpu"
    args = cmd + [str(wav), "--model", model, "--device", resolved_device,
                  "--compute_type", "float16" if resolved_device == "cuda" else "int8",
                  "--batch_size", str(batch_size),
                  "--output_format", "json", "--output_dir", str(out_dir)]
    if language:
        args += ["--language", language]
    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_TOKEN")
    if diarize and hf_token:
        args += ["--diarize", "--hf_token", hf_token]
    elif diarize:
        LOG.warning("Diarization skipped: set HF_TOKEN (pyannote model terms must be "
                    "accepted on Hugging Face) to enable speaker IDs.")
    run(args, dry_run=dry_run)
    expected = out_dir / f"{wav.stem}.json"
    if expected.exists():
        return expected
    found = sorted(out_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not found:
        raise PipelineError("whisperX finished but produced no JSON transcript.")
    return found[0]


def transcribe_faster_whisper(wav: Path, out_dir: Path, *, model: str = "small",
                              language: str | None = None) -> Path:
    """CPU-friendly faster-whisper fallback when whisperX is unavailable.

    No diarization or wav2vec2 alignment, but word timestamps are included.
    Writes whisperX-shaped JSON so downstream code is unchanged.
    """
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception as exc:
        raise PipelineError(
            "Neither whisperX nor faster-whisper is installed. Run ./setup.sh --gpu, "
            "pip install faster-whisper, or supply --transcript-json.") from exc
    LOG.info("Transcribing with faster-whisper '%s' on CPU (int8)...", model)
    whisper = WhisperModel(model, device="cpu", compute_type="int8")
    segments, info = whisper.transcribe(
        str(wav), language=language, word_timestamps=True, vad_filter=True, beam_size=5)
    payload_segments = []
    for seg in segments:
        payload_segments.append({
            "start": seg.start, "end": seg.end, "text": seg.text.strip(),
            "words": [{"word": w.word.strip(), "start": w.start, "end": w.end,
                       "score": w.probability} for w in (seg.words or [])],
        })
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{wav.stem}.faster-whisper.json"
    out.write_text(json.dumps({"language": info.language, "segments": payload_segments},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    return out


# ---------------------------------------------------------------- scenes
def scene_cuts(video: Path, *, threshold: float = 27.0) -> list[float]:
    """Scene-change timestamps via PySceneDetect, else FFmpeg scene filter."""
    try:
        from scenedetect import ContentDetector, detect  # type: ignore

        scenes = detect(str(video), ContentDetector(threshold=threshold))
        return [scene[0].get_seconds() for scene in scenes[1:]]
    except Exception:
        LOG.info("PySceneDetect unavailable - using FFmpeg scene detection.")
    proc = run(["ffmpeg", "-i", str(video),
                "-filter:v", "select='gt(scene,0.42)',showinfo",
                "-f", "null", "-"], capture=True, check=False)
    times = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", proc.stderr or "")]
    return sorted(times)


def snap_to_scene(value: float, cuts: list[float], *, window: float = 1.2,
                  direction: str = "nearest") -> float:
    near = [c for c in cuts if abs(c - value) <= window]
    if not near:
        return value
    if direction == "before":
        before = [c for c in near if c <= value]
        return max(before) if before else value
    if direction == "after":
        after = [c for c in near if c >= value]
        return min(after) if after else value
    return min(near, key=lambda c: abs(c - value))


# ---------------------------------------------------------------- dead air
def remove_dead_air(video: Path, out: Path, *, margin: float = 0.15,
                    threshold: str = "0.04", dry_run: bool = False) -> Path:
    cmd = tool_command(["auto-editor"], "auto_editor")
    if cmd:
        try:
            run(cmd + [str(video), "--margin", f"{margin}s",
                       "--edit", f"audio:threshold={threshold}",
                       "-c:v", "libx264", "-crf", "17", "-preset", "veryfast", "-c:a", "aac",
                       "-o", str(out)], dry_run=dry_run)
            if dry_run or out.exists():
                return out
        except PipelineError as exc:
            LOG.warning("auto-editor failed, using FFmpeg silence removal: %s", exc)
    else:
        LOG.warning("auto-editor not installed - using FFmpeg silence removal.")
    # FFmpeg fallback: drop long silences, keep natural short pauses.
    run(["ffmpeg", "-y", "-i", str(video),
         "-af", ("silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.15:"
                 "stop_periods=-1:stop_threshold=-42dB:stop_silence=0.35,"
                 "aresample=async=1"),
         "-c:v", "libx264", "-crf", "16", "-preset", "medium",
         "-c:a", "aac", "-b:a", "192k", str(out)], dry_run=dry_run)
    return out


def keep_ranges(video: Path, *, margin: float = 0.15,
                threshold: str = "0.04") -> list[tuple[float, float]] | None:
    """auto-editor keep-ranges in seconds, for remapping caption timings."""
    cmd = tool_command(["auto-editor"], "auto_editor")
    if not cmd:
        return None
    export = video.with_suffix(".chunks.json")
    try:
        run(cmd + [str(video), "--margin", f"{margin}s",
                   "--edit", f"audio:threshold={threshold}",
                   "--export", "v1", "-o", str(export)], capture=True)
        data = json.loads(export.read_text(encoding="utf-8"))
    except Exception as exc:
        LOG.warning("Could not export auto-editor chunks: %s", exc)
        return None
    from .utils import ffprobe_json

    fps = 30.0
    for stream in ffprobe_json(video).get("streams", []):
        if stream.get("codec_type") == "video" and stream.get("avg_frame_rate"):
            num, _, den = stream["avg_frame_rate"].partition("/")
            if float(den or 1):
                fps = float(num) / float(den or 1)
    ranges = []
    for chunk in data.get("chunks", []):
        start_f, end_f, speed = chunk[0], chunk[1], chunk[2]
        if speed != 99999:  # 99999 = cut in auto-editor v1 export
            ranges.append((start_f / fps, end_f / fps))
    return ranges or None


# ---------------------------------------------------------------- face focus
def _mediapipe_face_centres(video: Path, samples: int) -> list[float]:
    """Face centres via MediaPipe Face Detection, [] if unavailable."""
    try:
        import cv2  # type: ignore
        import mediapipe as mp  # type: ignore
    except Exception:
        return []
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return []
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    centres: list[float] = []
    try:
        with mp.solutions.face_detection.FaceDetection(
                model_selection=1, min_detection_confidence=0.5) as detector:
            for i in range(samples):
                if total:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + 0.5) / samples))
                ok, frame = cap.read()
                if not ok:
                    continue
                result = detector.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                if result.detections:
                    boxes = [d.location_data.relative_bounding_box
                             for d in result.detections]
                    box = max(boxes, key=lambda b: b.width * b.height)
                    centres.append(box.xmin + box.width / 2)
    except Exception as exc:
        LOG.info("MediaPipe face detection unavailable (%s).", exc)
        centres = []
    cap.release()
    return centres


def face_focus_x(video: Path, samples: int = 24) -> float:
    """Median horizontal face centre (0..1): MediaPipe, else OpenCV Haar, else 0.5."""
    centres = _mediapipe_face_centres(video, samples)
    if centres:
        centres.sort()
        LOG.info("MediaPipe face tracking: focus x=%.2f from %d samples.",
                 centres[len(centres) // 2], len(centres))
        return float(centres[len(centres) // 2])
    try:
        import cv2  # type: ignore
    except Exception:
        LOG.info("OpenCV unavailable - centre crop. Install opencv-python-headless "
                 "for face-aware cropping.")
        return 0.5
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return 0.5
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    if not hasattr(cv2, "CascadeClassifier"):
        LOG.info("OpenCV build has no Haar cascade - centre crop.")
        cap.release()
        return 0.5
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    centres: list[float] = []
    for i in range(samples):
        if total:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + 0.5) / samples))
        ok, frame = cap.read()
        if not ok:
            continue
        grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(grey, 1.15, 5, minSize=(60, 60))
        if len(faces):
            x, _y, w, _h = max(faces, key=lambda f: f[2] * f[3])
            centres.append((x + w / 2) / frame.shape[1])
    cap.release()
    if not centres:
        return 0.5
    centres.sort()
    return float(centres[len(centres) // 2])
