#!/usr/bin/env python3
"""Produce 100% original, upload-ready YouTube Shorts (no third-party footage).

Workflow: Hinglish script -> TTS voiceover per line (word timings estimated
proportionally inside each line, so captions stay synced) -> animated
gradient scene cards with big keyword/number pops -> lit-word/hype ASS
captions -> synthesised music bed + whoosh SFX -> loudnorm -14 LUFS ->
1080x1920 H.264/AAC MP4 + thumbnail + upload-pack.md.

Usage:
  python scripts/produce_shorts.py --out ~/workspace/your_files/shorts-upload-pack
Requires: ffmpeg, Pillow, /opt/hatch/bin/tts, bundled fonts in ../fonts.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shorts_pipeline.captions import Word, write_ass  # noqa: E402

VOICE = "avocado_v2:vdc_5723_hi_in_f34887d6"  # masculine Hindi (India), resonant
W, H, FPS = 1080, 1920, 30
GAP = 0.28  # silence between spoken lines

# Each line: (display/caption text, spoken text, big on-screen text, sub-label)
SHORTS = [
    {
        "slug": "01-final-year-live-ai-product",
        "label": "DAY 1  •  FINAL YEAR",
        "hook": "Final year. Full pressure.",
        "preset": "lit-word",
        "palette": ((10, 18, 38), (8, 74, 84), (255, 176, 32)),
        "title": "Final year mein sirf apply nahi, product banaya 🔥",
        "description": (
            "Placement season mein sab apply kar rahe the. Maine ek live AI "
            "product bana diya — RetainAI, jo customer churn predict karta hai.\n"
            "206,146 rows par trained, AUC 0.84, live on the internet.\n"
            "Degree interview dilati hai, product yaad dilata hai.\n\n"
            "#shorts #finalyear #placement #ai #machinelearning #btech #hinglish #buildinpublic"
        ),
        "pinned": "Tum final year mein ho? Sirf apply kar rahe ho ya kuch bana bhi rahe ho? 👇",
        "thumb": ("FINAL YEAR\nMEIN LIVE\nAI PRODUCT", "206K rows • AUC 0.84"),
        "lines": [
            ("Final year hai. Placement pressure full hai.",
             "Final year hai. Placement pressure full hai.",
             "FINAL YEAR.\nFULL PRESSURE.", "placement season"),
            ("Sab apply kar rahe the, main bhi. Par sirf apply karna enough nahi tha.",
             "Sab apply kar rahe the, main bhi. Par sirf apply karna enough nahi tha.",
             "SIRF APPLY\nENOUGH NAHI", "soch badli"),
            ("Toh maine ek live AI product bana diya. RetainAI.",
             "Toh maine ek live AI product bana diya. Retain AI.",
             "RetainAI", "live AI product"),
            ("Ye customer churn predict karta hai. Kaun jaane wala hai, pehle bata deta hai.",
             "Ye customer churn predict karta hai. Kaun jaane wala hai, pehle bata deta hai.",
             "CHURN\nPREDICTION", "kaun jaane wala hai?"),
            ("206,146 rows par train kiya. AUC 0.84.",
             "Do lakh chhah hazaar rows par train kiya. A U C zero point eight four.",
             "206,146 ROWS\nAUC 0.84", "real data, real numbers"),
            ("Live hai internet par. Login, dashboard, real data — sab kuch.",
             "Live hai internet par. Login, dashboard, real data, sab kuch.",
             "LIVE ON\nTHE INTERNET", "retainai.duckdns.org"),
            ("Degree interview dilati hai. Product yaad dilata hai.",
             "Degree interview dilati hai. Product yaad dilata hai.",
             "DEGREE vs\nPRODUCT", "yaad kisko rakhte hain?"),
            ("Main Yaseen. Day 2 ke liye follow karo.",
             "Main Yaseen. Day two ke liye follow karo.",
             "FOLLOW\nFOR DAY 2", "roz ek real build"),
        ],
    },
    {
        "slug": "02-3-free-ai-tools-2027",
        "label": "DAY 1  •  3 FREE AI TOOLS",
        "hook": "3 free AI tools. 2027.",
        "preset": "hype",
        "palette": ((16, 10, 40), (70, 16, 92), (0, 229, 255)),
        "title": "2027 ke 3 free AI tools jo har student ko aane chahiye",
        "description": (
            "Final year ho aur AI mein ghusna hai? Ye 3 open-source tools seekh lo:\n"
            "1) yt-dlp — video download + process\n"
            "2) Whisper — audio to word-by-word text, automatic captions\n"
            "3) Ollama — apne laptop par AI model, zero API bill\n"
            "Teeno free, teeno real projects mein use hote hain.\n\n"
            "#shorts #aitools #opensource #finalyear #btech #hinglish #ollama #whisper"
        ),
        "pinned": "Teeno mein se pehle kaunsa try karoge — yt-dlp, Whisper ya Ollama? 👇",
        "thumb": ("3 FREE\nAI TOOLS\n2027", "yt-dlp • Whisper • Ollama"),
        "lines": [
            ("2027 mein final year ho? Ye 3 free AI tools seekh lo.",
             "Do hazaar sattais mein final year ho? Ye teen free A I tools seekh lo.",
             "3 FREE\nAI TOOLS", "2027 edition"),
            ("Number 1: yt-dlp. Video download aur process karne ka sabse powerful tool.",
             "Number one, Y T D L P. Video download aur process karne ka sabse powerful tool.",
             "1  yt-dlp", "video download + process"),
            ("Number 2: Whisper. Audio ko word-by-word text mein badal deta hai.",
             "Number two, Whisper. Audio ko word by word text mein badal deta hai.",
             "2  WHISPER", "automatic captions"),
            ("Captions, notes, subtitles — sab automatic, bilkul free.",
             "Captions, notes, subtitles, sab automatic, bilkul free.",
             "CAPTIONS\nAUTOMATIC", "no manual typing"),
            ("Number 3: Ollama. Apne laptop par AI model chalao.",
             "Number three, Ollama. Apne laptop par A I model chalao.",
             "3  OLLAMA", "local AI models"),
            ("No API bill. No internet tension. Model tumhara, data tumhara.",
             "No A P I bill. No internet tension. Model tumhara, data tumhara.",
             "ZERO\nAPI BILL", "data bhi tumhara"),
            ("Tool seekhna skill nahi. Tool se kuch banana skill hai.",
             "Tool seekhna skill nahi hai. Tool se kuch banana skill hai.",
             "BANANA\n= SKILL", "sirf seekhna kaafi nahi"),
            ("Ek tool chuno. Is week ek chhota project banao. Follow for Day 2.",
             "Ek tool chuno. Is week ek chhota project banao. Follow for day two.",
             "FOLLOW\nFOR DAY 2", "is week ek project"),
        ],
    },
    {
        "slug": "03-churn-prediction-40-seconds",
        "label": "AI SAMJHO  •  40 SECONDS",
        "hook": "Customer jaane se pehle signal deta hai",
        "preset": "lit-word",
        "palette": ((8, 26, 22), (10, 84, 62), (255, 209, 102)),
        "title": "Customer churn prediction, 40 seconds mein samjho 📊",
        "description": (
            "Churn prediction matlab: customer jaane se pehle pehchanna.\n"
            "Model purana data dekhta hai, har customer ko 0–100 risk score deta hai.\n"
            "Score 80+ = danger, turant action. Mera model: 206,146 rows, AUC 0.84.\n"
            "Guess nahi, data hai.\n\n"
            "#shorts #machinelearning #datascience #ai #hinglish #churn #btech"
        ),
        "pinned": "Risk score 80+ wale customer ko pehle call karoge ya offer bhejoge? 👇",
        "thumb": ("CHURN\nPREDICTION\n40 SECONDS", "risk score 0–100"),
        "lines": [
            ("Customer jaane se pehle signal deta hai. Samjho churn prediction.",
             "Customer jaane se pehle signal deta hai. Samjho churn prediction.",
             "CHURN\nPREDICTION", "signal pehle aata hai"),
            ("Churn matlab: customer company chhod ke chala gaya.",
             "Churn matlab, customer company chhod ke chala gaya.",
             "CHURN =\nCUSTOMER GAYA", "simple matlab"),
            ("Model purana data dekhta hai. Kaun gaya, kaun ruka, aur kyun.",
             "Model purana data dekhta hai. Kaun gaya, kaun ruka, aur kyun.",
             "PURANA DATA\nSEEKHTA HAI", "kaun gaya, kaun ruka"),
            ("Phir har customer ko risk score deta hai. 0 se 100 tak.",
             "Phir har customer ko risk score deta hai. Zero se hundred tak.",
             "RISK SCORE\n0 – 100", "har customer, ek number"),
            ("Score 80 plus? Danger. Turant call karo, offer do, roko.",
             "Score eighty plus? Danger. Turant call karo, offer do, roko.",
             "80+ = DANGER", "turant action lo"),
            ("Mere model ne 206,146 rows se seekha. AUC 0.84.",
             "Mere model ne do lakh chhah hazaar rows se seekha. A U C zero point eight four.",
             "206,146 ROWS\nAUC 0.84", "mera real model"),
            ("Jaane wale ko pehle pehchanna — guess nahi, data hai.",
             "Jaane wale ko pehle pehchanna, guess nahi, data hai.",
             "GUESS NAHI\nDATA HAI", "yahi hai ML ki power"),
            ("Aise hi AI, simple Hinglish mein. Follow for Day 2.",
             "Aise hi A I, simple Hinglish mein. Follow for day two.",
             "FOLLOW\nFOR DAY 2", "roz ek AI concept"),
        ],
    },
]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd[:8]), "...", flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if res.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {res.stderr[-1500:]}")
    return res


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", str(path)]).stdout.strip()
    return float(out)


def tts_line(text: str, out: Path) -> Path:
    if out.exists() and out.stat().st_size > 2000:
        return out
    run(["/opt/hatch/bin/tts", "speak", "--voice", VOICE, "--language", "hi",
         "--speed", "108", "--output", str(out), "--text-stdin"], input=text)
    return out


def scene_png(path: Path, label: str, big: str, sub: str, palette, accent_first=False):
    from PIL import Image, ImageDraw, ImageFont

    top, bottom, accent = palette
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / H
        row = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(0, W, 4):
            for dx in range(4):
                px[x + dx, y] = row
    d = ImageDraw.Draw(img, "RGBA")
    for gx in range(90, W, 90):  # subtle dot grid
        for gy in range(120, H - 500, 90):
            d.ellipse([gx - 3, gy - 3, gx + 3, gy + 3], fill=(255, 255, 255, 26))
    d.ellipse([W - 420, -260, W + 260, 420], fill=accent + (36,))
    d.ellipse([-300, H - 900, 260, H - 340], fill=accent + (28,))

    def font(name, size):
        return ImageFont.truetype(str(ROOT / "fonts" / name), size)

    d.rounded_rectangle([64, 92, 64 + 30 + d.textlength(label, font=font("Poppins-Bold.ttf", 40)), 168],
                        radius=38, fill=accent + (255,))
    d.text((94, 108), label, font=font("Poppins-Bold.ttf", 40), fill=(12, 14, 24))
    # Big text, auto-fit
    size = 190
    while size > 70:
        f = font("Anton-Regular.ttf", size)
        if max(d.textlength(l, font=f) for l in big.split("\n")) <= W - 140:
            break
        size -= 10
    f = font("Anton-Regular.ttf", size)
    lines = big.split("\n")
    line_h = int(size * 1.08)
    y0 = 560 - (len(lines) * line_h) // 2
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f)
        colour = accent if (accent_first and i == 0) or any(c.isdigit() for c in line) else (255, 255, 255)
        d.text(((W - tw) / 2 + 5, y0 + i * line_h + 6), line, font=f, fill=(0, 0, 0, 160))
        d.text(((W - tw) / 2, y0 + i * line_h), line, font=f, fill=colour)
    bar_y = y0 + len(lines) * line_h + 46
    d.rounded_rectangle([W // 2 - 90, bar_y, W // 2 + 90, bar_y + 14], radius=7, fill=accent)
    sf = font("Poppins-Bold.ttf", 52)
    d.text(((W - d.textlength(sub, font=sf)) / 2, bar_y + 44), sub, font=sf, fill=(230, 238, 255))
    img.save(path)
    return path


def thumbnail(path: Path, label: str, big: str, sub: str, palette):
    scene_png(path.with_suffix(".png"), label, big, sub, palette, accent_first=True)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(path.with_suffix(".png")),
         "-q:v", "3", str(path)])
    return path


def produce(short: dict, out_dir: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    # 1) Voiceover per line + word timings
    words: list[Word] = []
    voice_files, scene_durs, cursor = [], [], 0.0
    for i, (display, spoken, big, sub) in enumerate(short["lines"]):
        vf = tts_line(spoken, work / f"voice{i:02d}.mp3")
        dur = duration(vf)
        voice_files.append(vf)
        scene_durs.append(dur + GAP)
        tokens = display.replace("—", " ").split()
        weights = [max(2, len(t)) for t in tokens]
        total_w = sum(weights)
        t = cursor
        for tok, wgt in zip(tokens, weights):
            step = dur * wgt / total_w
            words.append(Word(tok, t, t + step))
            t += step
        cursor += dur + GAP
    total = cursor + 0.4
    print(short["slug"], "voice+gap duration", round(total, 1))

    # 2) Scene cards -> zooming segments -> concat
    seg_files = []
    for i, ((_, _, big, sub), dur) in enumerate(zip(short["lines"], scene_durs)):
        png = scene_png(work / f"scene{i:02d}.png", short["label"], big, sub,
                        short["palette"], accent_first=(i == 0))
        seg = work / f"seg{i:02d}.mp4"
        frames = max(2, int(dur * FPS))
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(png),
             "-vf", (f"scale=1188:2112,zoompan=z='1+0.07*on/{frames}':"
                     f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:"
                     f"s={W}x{H}:fps={FPS},fade=t=in:st=0:d=0.18"),
             "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "17", "-pix_fmt", "yuv420p", str(seg)])
        seg_files.append(seg)
    concat_list = work / "concat.txt"
    concat_list.write_text("".join(f"file '{s}'\n" for s in seg_files))
    silent = work / "silent.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
         "-i", str(concat_list), "-c", "copy", str(silent)])

    # 3) Captions ASS (hook banner + outro card handled in last scene text)
    ass = write_ass(words, work / "captions.ass", style=short["preset"],
                    hook=short["hook"], fx=True, outro_text="", duration=total)

    # 4) Audio: voice lines with gaps + synth pad music + whoosh at scene cuts
    inputs, graph, labels = [], [], []
    for i, vf in enumerate(voice_files):
        inputs += ["-i", str(vf)]
        start_ms = int(sum(scene_durs[:i]) * 1000)
        graph.append(f"[{i + 1}:a]aresample=48000,adelay={start_ms}|{start_ms}[v{i}]")
        labels.append(f"[v{i}]")
    n = len(voice_files)
    # Pad: A minor-ish chord sines, slow tremolo, very low
    for j, freq in enumerate([110, 164.81, 220, 261.63]):
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={total:.2f}"]
        graph.append(f"[{n + 1 + j}:a]volume=0.05,tremolo=f=0.25:d=0.5[p{j}]")
        labels.append(f"[p{j}]")
    # Soft pulse beat every 0.5s under pad
    inputs += ["-f", "lavfi", "-i",
               f"sine=frequency=55:duration={total:.2f}"]
    graph.append(f"[{n + 5}:a]volume=0.10,tremolo=f=2:d=0.9[beat]")
    labels.append("[beat]")
    # Whooshes at scene boundaries
    bounds = [sum(scene_durs[:i]) for i in range(1, len(scene_durs))]
    for j, at in enumerate(bounds):
        inputs += ["-f", "lavfi", "-i",
                   "anoisesrc=color=pink:duration=0.35:sample_rate=48000"]
        graph.append(f"[{n + 6 + j}:a]bandpass=f=900:w=700,volume=0.16,"
                     f"afade=t=in:d=0.12,afade=t=out:st=0.18:d=0.17,"
                     f"adelay={int(at * 1000)}|{int(at * 1000)}[w{j}]")
        labels.append(f"[w{j}]")
    graph.append("".join(labels) +
                 f"amix=inputs={len(labels)}:duration=longest:normalize=0,"
                 f"atrim=0:{total:.2f},afade=t=in:d=0.2,"
                 f"afade=t=out:st={total - 0.8:.2f}:d=0.8,"
                 "loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    out_mp4 = out_dir / f"{short['slug']}.mp4"
    fonts_dir = ROOT / "fonts"
    n_inputs = 1 + len(voice_files) + 5 + len(bounds)
    inputs += ["-f", "lavfi", "-i",
               f"color=c=0xFFD60A@0.95:s={W}x16:d={total:.2f}:r={FPS}"]
    graph.append(
        f"[0:v]fade=t=in:st=0:d=0.4:c=white,"
        f"fade=t=out:st={total - 0.7:.2f}:d=0.7:c=black,"
        f"subtitles={ass.name}:fontsdir={fonts_dir}[vbase]")
    graph.append(f"[vbase][{n_inputs}:v]overlay="
                 f"x='-{W}+{W}*t/{total:.2f}':y=H-16[vout]")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), *inputs,
         "-filter_complex", ";".join(graph),
         "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
         "-crf", "17", "-maxrate", "16M", "-bufsize", "32M",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-t", f"{total:.2f}", "-movflags", "+faststart", str(out_mp4)],
        cwd=work)
    # Single-pass loudnorm undershoots (~-15.6); measure and gain to -14.1.
    import re as _re
    probe = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(out_mp4), "-af",
         "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    m = _re.search(r'"input_i"\s*:\s*"(-?[0-9.]+)"', probe)
    if m:
        gain = (-14.1 - float(m.group(1))) * 0.35  # empirical: re-encode measure shifts
        fixed = work / "final-fixed.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(out_mp4), "-c:v", "copy",
             "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", str(fixed)])
        fixed.replace(out_mp4)
    thumb = thumbnail(out_dir / f"{short['slug']}-thumbnail.jpg",
                      short["label"], short["thumb"][0], short["thumb"][1],
                      short["palette"])
    return {"slug": short["slug"], "mp4": str(out_mp4), "thumbnail": str(thumb),
            "duration": round(duration(out_mp4), 2), "title": short["title"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", default="", help="slug substring filter")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    for short in SHORTS:
        if args.only and args.only not in short["slug"]:
            continue
        results.append(produce(short, args.out,
                               args.out / ".work" / short["slug"]))
    pack = ["# Upload pack — original Shorts (100% original, safe to upload)\n"]
    for short, res in zip([s for s in SHORTS if not args.only or args.only in s["slug"]],
                          results):
        pack += [f"## {res['slug']}  ({res['duration']}s)\n",
                 f"**Title:** {short['title']}\n",
                 f"**Description:**\n\n{short['description']}\n",
                 f"**Pinned comment:** {short['pinned']}\n",
                 f"**File:** `{res['mp4']}`  •  **Thumbnail:** `{res['thumbnail']}`\n"]
    (args.out / "upload-pack.md").write_text("\n".join(pack), encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
