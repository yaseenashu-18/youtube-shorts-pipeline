from __future__ import annotations

import logging
from pathlib import Path

from .utils import Clip, run

LOG = logging.getLogger("shorts_pipeline")
WIDTH, HEIGHT = 1080, 1920


def cut_and_mux(video: Path, vocals: Path, clip: Clip, out: Path, *,
                bed: Path | None = None, bed_db: float = -20.0,
                dry_run: bool = False) -> Path:
    """Cut one segment, explicitly muxing the enhanced vocal track back in."""
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y",
           "-ss", f"{clip.start:.3f}", "-to", f"{clip.end:.3f}", "-i", str(video),
           "-ss", f"{clip.start:.3f}", "-to", f"{clip.end:.3f}", "-i", str(vocals)]
    if bed is not None:
        cmd += ["-ss", f"{clip.start:.3f}", "-to", f"{clip.end:.3f}", "-i", str(bed),
                "-filter_complex",
                f"[1:a]aresample=44100[v];[2:a]aresample=44100,volume={bed_db}dB[b];"
                "[v][b]amix=inputs=2:duration=first:dropout_transition=0[a]",
                "-map", "0:v:0", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v:0", "-map", "1:a:0"]
    cmd += ["-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
            "-shortest", str(out)]
    run(cmd, dry_run=dry_run)
    return out


def _layout_filter(layout: str, focus_x: float) -> str:
    if layout == "blur":
        return ("split[a][b];"
                f"[a]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={WIDTH}:{HEIGHT},boxblur=42:5,eq=brightness=-0.07:saturation=0.85[bg];"
                f"[b]scale={WIDTH}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    if layout == "fit":
        return (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
                f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:black")
    focus = min(1.0, max(0.0, focus_x))
    return (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT}:(iw-{WIDTH})*{focus:.3f}:(ih-{HEIGHT})/2")


def render_vertical(source: Path, ass: Path | None, out: Path, *,
                    layout: str = "crop", focus_x: float = 0.5, fps: int = 30,
                    overlay: Path | None = None, loudness: float = -14.0,
                    crf: int = 16, dry_run: bool = False) -> Path:
    """Final 9:16 render: layout + karaoke captions + loudness-normalised audio."""
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = _layout_filter(layout, focus_x)
    vf += f",fps={fps},setsar=1"
    if ass is not None:
        # Run from the .ass folder so no path escaping is needed.
        vf += f",subtitles={ass.name}"

    cmd = ["ffmpeg", "-y", "-i", str(source)]
    if overlay is not None:
        cmd += ["-i", str(overlay)]
        filter_complex = (
            f"[0:v]{vf}[base];"
            f"[1:v]scale={WIDTH}:-1[ov];"
            "[base][ov]overlay=(W-w)/2:H-h-520:format=auto[v]"
        )
        cmd += ["-filter_complex", filter_complex, "-map", "[v]", "-map", "0:a:0"]
    else:
        cmd += ["-vf", vf, "-map", "0:v:0", "-map", "0:a:0"]
    cmd += ["-af", f"loudnorm=I={loudness}:TP=-1.5:LRA=11,aresample=48000",
            "-c:v", "libx264", "-profile:v", "high", "-crf", str(crf),
            "-preset", "medium", "-maxrate", "16M", "-bufsize", "32M",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(out)]
    run(cmd, cwd=ass.parent if ass else None, dry_run=dry_run)
    return out


def render_manim_overlay(scene_file: Path, scene_name: str, out_dir: Path, *,
                         dry_run: bool = False) -> Path | None:
    """Transparent Manim overlay (-t -qh). Returns None if Manim is absent."""
    from .utils import tool_command

    cmd = tool_command(["manim"], "manim")
    if not cmd:
        LOG.warning("Manim not installed - skipping diagram overlay.")
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    run(cmd + ["render", "-t", "-qh", "--media_dir", str(out_dir),
               str(scene_file), scene_name], dry_run=dry_run)
    found = sorted(out_dir.rglob("*.mov")) + sorted(out_dir.rglob("*.webm"))
    return found[-1] if found else None


def concat_clips(clips: list[Path], out: Path, *, dry_run: bool = False) -> Path:
    """OpenMontage-style multi-clip assembly (same codec/resolution inputs)."""
    listing = out.parent / "concat.txt"
    listing.parent.mkdir(parents=True, exist_ok=True)
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in clips), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", str(out)], dry_run=dry_run)
    return out
