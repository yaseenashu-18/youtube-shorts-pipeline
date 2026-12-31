from __future__ import annotations

import logging
from pathlib import Path

from .utils import Clip, media_duration, run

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


def _layout_filter(layout: str, focus_x: float, crop_offset_y: float = 0.0,
                   width: int = WIDTH, height: int = HEIGHT) -> str:
    if layout == "blur":
        return ("split[a][b];"
                f"[a]scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},boxblur=42:5,eq=brightness=-0.07:saturation=0.85[bg];"
                f"[b]scale={width}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    if layout == "fit":
        return (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black")
    focus = min(1.0, max(0.0, focus_x))
    y_frac = min(1.0, max(0.0, 0.5 + crop_offset_y))
    return (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:(iw-{width})*{focus:.3f}:(ih-{height})*{y_frac:.3f}")


def _make_sfx(out_dir: Path) -> tuple[Path, Path]:
    """Synthesised royalty-free whoosh + pop cues (no external assets)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    whoosh, pop = out_dir / "whoosh.wav", out_dir / "pop.wav"
    if not whoosh.exists():
        run(["ffmpeg", "-y", "-f", "lavfi",
             "-i", "anoisesrc=d=0.55:c=pink:a=0.5",
             "-af", "bandpass=f=900:w=1400,afade=t=in:d=0.18,afade=t=out:st=0.3:d=0.25",
             "-ar", "48000", str(whoosh)])
    if not pop.exists():
        run(["ffmpeg", "-y", "-f", "lavfi",
             "-i", "sine=frequency=740:d=0.09",
             "-af", "afade=t=out:d=0.09", "-ar", "48000", str(pop)])
    return whoosh, pop


def render_vertical(source: Path, ass: Path | None, out: Path, *,
                    layout: str = "crop", focus_x: float = 0.5, fps: int = 30,
                    overlay: Path | None = None, loudness: float = -14.0,
                    crf: int = 16, dry_run: bool = False, fx: bool = False,
                    crop_offset_y: float = 0.0, subtitle_mask: bool = False,
                    sfx_times: list[float] | None = None,
                    width: int = WIDTH, height: int = HEIGHT,
                    music: Path | None = None, music_volume: float = 0.12,
                    logo: Path | None = None, speed: float = 1.0,
                    transition: str = "punch") -> Path:
    """Final 9:16 render: layout + karaoke captions + loudness-normalised audio.

    fx adds a gentle punch-in zoom cycle, a progress bar, and whoosh/pop SFX
    mixed low under the dialogue before loudness normalisation.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = _layout_filter(layout, focus_x, crop_offset_y, width, height)
    if subtitle_mask:
        vf += ",drawbox=x=0:y=ih*0.875:w=iw:h=ih*0.125:color=black@1.0:t=fill"
    duration = max(1.0, media_duration(source)) if not dry_run else 30.0
    if fx:
        # Opening graphics: punch-in zoom that settles, colour grade,
        # vignette, white flash-in; closing effect: fade to black.
        zoom = "1+0.20*exp(-3.2*t)+0.08*(0.5-0.5*cos(2*PI*t/7))"
        vf += (f",scale=w='{width}*({zoom})':h='{height}*({zoom})':eval=frame"
               f",crop={width}:{height}"
               ",eq=contrast=1.06:saturation=1.16:brightness=0.01"
               ",vignette=PI/5,unsharp=5:5:0.6:5:5:0.0"
               + (",fade=t=in:st=0:d=0.45:c=white" if transition == "punch"
                  else ",fade=t=in:st=0:d=0.35:c=black" if transition == "fade"
                  else ",rgbashift=rh=8:bh=-8:enable='lt(t,0.5)'"
                       ",fade=t=in:st=0:d=0.3:c=white" if transition == "glitch"
                  else ",boxblur=18:2:enable='lt(t,0.4)'"
                       ",fade=t=in:st=0:d=0.3:c=white" if transition == "whip"
                  else "")
               + f",fade=t=out:st={max(0.0, duration - 0.8):.2f}:d=0.8:c=black")
    if speed != 1.0:
        vf += f",setpts=PTS/{speed}"
    vf += f",fps={fps},setsar=1"
    if ass is not None:
        # Run from the .ass folder so no path escaping is needed.
        fonts_dir = Path(__file__).resolve().parent.parent / "fonts"
        vf += f",subtitles={ass.name}"
        if fonts_dir.exists():
            vf += f":fontsdir={fonts_dir}"

    cmd = ["ffmpeg", "-y", "-i", str(source)]
    inputs = 1
    graph = [f"[0:v]{vf}[base]"]
    video_label = "[base]"
    if overlay is not None:
        cmd += ["-i", str(overlay)]
        graph.append(f"[{inputs}:v]scale={WIDTH}:-1[ov]")
        graph.append("[base][ov]overlay=(W-w)/2:H-h-520:format=auto[v]")
        video_label = "[v]"
        inputs += 1
    if fx and not dry_run:
        cmd += ["-f", "lavfi", "-i",
                f"color=c=0x00E5FF@0.9:s={width}x14:d={duration:.2f}:r={fps}"]
        graph.append(f"{video_label}[{inputs}:v]overlay="
                     f"x='-{width}+{width}*t/{duration:.2f}':y=H-14[vbar]")
        video_label = "[vbar]"
        inputs += 1
    if logo is not None and not dry_run:
        cmd += ["-i", str(logo)]
        graph.append(f"[{inputs}:v]scale=170:-1,format=rgba,"
                     "colorchannelmixer=aa=0.92[logo]")
        graph.append(f"{video_label}[logo]overlay=W-w-36:36[vlogo]")
        video_label = "[vlogo]"
        inputs += 1
    audio_graph = f"[0:a]aresample=48000"
    if speed != 1.0:
        audio_graph += f",atempo={speed}"
    audio_graph += "[a0]"
    audio_label = "[a0]"
    if fx and not dry_run:
        whoosh, pop = _make_sfx(out.parent / ".sfx")
        cmd += ["-i", str(whoosh), "-i", str(pop)]
        pops = [t for t in (sfx_times or []) if 0.3 < t < 600][:6]
        graph.append(f"[{inputs}:a]asplit=2[sw0][sw1]")
        graph.append("[sw0]volume=0.22,adelay=60|60[sw]")
        outro_ms = int(max(0.0, duration - 1.25) * 1000)
        graph.append(f"[sw1]volume=0.18,adelay={outro_ms}|{outro_ms}[swo]")
        labels = ["[a0]", "[sw]", "[swo]"]
        if pops:
            graph.append(f"[{inputs + 1}:a]asplit={len(pops)}"
                         + "".join(f"[p{i}]" for i in range(len(pops))))
            for i, t in enumerate(pops):
                ms = int(t * 1000)
                graph.append(f"[p{i}]volume=0.16,adelay={ms}|{ms}[pop{i}]")
                labels.append(f"[pop{i}]")
        graph.append("".join(labels)
                     + f"amix=inputs={len(labels)}:duration=first"
                       ":dropout_transition=0[a]")
        audio_label = "[a]"
    if music is not None and not dry_run:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        graph.append(f"[{inputs}:a]aresample=48000,volume={music_volume},"
                     f"atrim=0:{duration:.2f}[music]")
        graph.append(f"{audio_label}[music]amix=inputs=2:duration=first"
                     ":dropout_transition=0[amixed]")
        audio_label = "[amixed]"
        inputs += 1
    graph.append(audio_graph)
    fade = (f"afade=t=in:st=0:d=0.15,"
            f"afade=t=out:st={max(0.0, duration - 0.8):.2f}:d=0.8,"
            if fx and not dry_run else "")
    graph.append(f"{audio_label}{fade}loudnorm=I={loudness}:TP=-1.5:LRA=11,"
                 "aresample=48000[aout]")
    cmd += ["-filter_complex", ";".join(graph),
            "-map", video_label, "-map", "[aout]"]
    cmd += [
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
