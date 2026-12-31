#!/usr/bin/env python3
"""Topic -> Google Flow storyboard pack -> assembled 9:16 Short.

Flow (Veo) generates the video clips in the cloud; this script does
everything around it:

  1. storyboard:  python scripts/flow_short.py storyboard \
       --topic "What if a train had to flap its wings to fly?" \
       --llm none --out ~/workspace/your_files/flow-short-test
     Writes storyboard.json + prompts.md: 5 scenes x 8s, each with a
     narration line, start/end-frame image prompts and a paste-ready
     Flow video prompt (camera, action, SFX, style + character lock
     repeated verbatim in every prompt for consistency).
     Credit math: Veo 3.1 Lite in Flow = 10 credits/clip, free tier
     50 credits/day -> one 5-scene Short per day.

  2. assemble:    python scripts/flow_short.py assemble \
       --storyboard <dir>/storyboard.json --clips <dir-with-scene1.mp4..> \
       --out <dir>
     Stitches clips, adds TTS voiceover (or --keep-clip-audio), hype
     captions, music/SFX bed, loudnorm -14 LUFS, 1080x1920 + thumbnail.
     --placeholder generates local test clips first so assembly can be
     proven before any Flow clips exist (clearly labelled).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from shorts_pipeline.captions import Word, write_ass  # noqa: E402

STYLE_LOCK = ("Glossy 3D animated film, Pixar-style render, bright saturated "
              "colors, cinematic sunlight, fluffy clouds, ultra clean, "
              "vertical 9:16, no text, no watermark, no subtitles.")
CHARACTER_LOCK = ("The same cute cartoon train in every scene: glossy red "
                  "boiler, round blue smiling face with big brown eyes, blue "
                  "cab, cream roof, brass bell, red wheels, and huge yellow "
                  "feathered bird wings on both sides.")

TRAIN_SCENES = [
    {"narration": "What if a train had to flap its wings to fly?",
     "action": "The winged train sits proudly on an airport runway, wings "
               "raised high, then starts flapping slowly, dust swirling, "
               "train bouncing but not lifting.",
     "camera": "low angle push-in, slight orbit",
     "sfx": "huge feather whooshes, metal creaking, cheerful orchestral swell"},
    {"narration": "Problem! Four hundred tons is way too heavy. "
                  "So drop the luggage cars!",
     "action": "Wings flap frantically, the two passenger cars uncouple and "
               "drop away behind with suitcases bouncing out, train lurches "
               "upward a few meters.",
     "camera": "tracking shot from the side, quick zoom on falling cars",
     "sfx": "coupling clank, suitcases thudding, frantic flapping, comedic slide whistle"},
    {"narration": "It works! The train is flying! Slowly. Very, very slowly.",
     "action": "The train flies majestically but very slowly through fluffy "
               "clouds, wings flapping in slow motion, birds overtaking it "
               "easily, conductor waving from the cab.",
     "camera": "aerial orbit around the train, clouds drifting past",
     "sfx": "wind, gentle wing beats, birds chirping, dreamy strings"},
    {"narration": "New problem: wings get tired. Fix? Giant running legs!",
     "action": "Wings droop exhausted and the train sinks, then giant "
               "cartoon legs with red sneakers pop out underneath and sprint "
               "through the clouds, train speeding up, shaking with power.",
     "camera": "dynamic chase shot, speed lines in clouds",
     "sfx": "tired creaking, boing as legs appear, rapid footsteps on clouds, rising drums"},
    {"narration": "And that is why trains stay on tracks. "
                  "Follow for the next impossible machine!",
     "action": "The exhausted train lands back on railway tracks at golden "
               "sunset, wings folding, happy relieved smile, confetti of "
               "feathers falling.",
     "camera": "slow pull-back to wide sunset shot",
     "sfx": "soft landing thud, relieved sigh, warm piano outro"},
]

DAILY_PLAN = """## Daily production plan (hybrid)

### Track A - Flow hero video (1/day, best quality + storyline consistency)
- 5 scenes x 8s = 40s Short, Veo 3.1 Lite at 10 credits/clip = 50 credits,
  exactly the free daily allowance. One hero Short per day, no more.
- Retake reserve strategy (recommended): generate 4 scenes first (40 credits),
  keep 10 credits in reserve for ONE retake of the weakest scene; only spend
  the 5th scene credit when scenes 1-4 are approved. Alternative: 5 scenes
  with no retake budget - a bad scene then waits until tomorrow's credits.
- Consistency: same start-frame ingredient image + style/character lock text
  verbatim in every prompt; extend from the previous clip's last frame where
  Flow allows.
- Peak hours: free-tier generation can be blocked/slow at peak times; run
  the hero generation off-peak (early morning IST works well).

### Track B - open-source volume (unlimited, same day)
- Originals: scripts/produce_shorts.py (script -> TTS voiceover -> animated
  scene cards -> hype/lit-word captions -> music/SFX -> -14 LUFS).
- Clipping: pipeline.py on Yaseen's own long videos (auto-clips, Hinglish
  Latin captions, 34 presets, virality score + description).
- Brains: local Ollama Gemma4 (e2b on this VM, e4b on Colab T4) for scripts,
  hooks, highlight scoring, Hinglish transliteration, descriptions.
- Voice: Kokoro local when installed, house TTS fallback.
- Cadence: 1 Flow hero + 2-3 Track B Shorts/day; hero gets the pinned slot,
  Track B fills the feed and tests topics cheaply before spending Flow credits.
"""


def build_storyboard(topic: str, provider: str) -> dict:
    scenes = None
    if provider != "none":
        from shorts_pipeline import llm as llm_pass
        prompt = f"""Write a 40-second vertical Short as 5 scenes of 8 seconds.
Topic: {topic}
Structure: curiosity hook, problem, funny fix, new problem + bigger fix,
punchline ending. Energetic English narration, one line per scene
(max 16 words). Return ONLY JSON:
{{"title": "...", "hook": "<max 6 words>", "character_lock": "<one sentence describing the main character/object, identical in every scene>",
  "scenes": [{{"narration": "...", "action": "<visual action>", "camera": "...", "sfx": "..."}}]}}"""
        result = llm_pass.complete_json(prompt, provider=provider)
        if isinstance(result, dict) and len(result.get("scenes", [])) == 5:
            scenes = result
    if scenes is None:
        scenes = {"title": "What If a Train Had to Flap Its Wings?",
                  "hook": "A TRAIN... WITH WINGS?",
                  "character_lock": CHARACTER_LOCK, "scenes": TRAIN_SCENES}
    out_scenes = []
    for i, sc in enumerate(scenes["scenes"], 1):
        lock = scenes.get("character_lock", CHARACTER_LOCK)
        start_prompt = (f"{STYLE_LOCK} {lock} Scene: {sc['action']} "
                        f"Opening frame, subject centered.")
        end_prompt = (f"{STYLE_LOCK} {lock} Scene: {sc['action']} "
                      f"Final frame of the action, subject centered.")
        video_prompt = (f"{STYLE_LOCK} {lock} Action: {sc['action']} "
                        f"Camera: {sc['camera']}. "
                        f"Audio: energetic narrator says \"{sc['narration']}\" "
                        f"SFX: {sc['sfx']}. 8 seconds, smooth continuous motion, "
                        f"same character design throughout.")
        out_scenes.append({
            "index": i, "seconds": 8, "narration": sc["narration"],
            "action": sc["action"], "camera": sc["camera"], "sfx": sc["sfx"],
            "start_frame_prompt": start_prompt,
            "end_frame_prompt": end_prompt,
            "flow_video_prompt": video_prompt,
            "clip_file": f"scene{i}.mp4",
        })
    return {"topic": topic, "title": scenes["title"], "hook": scenes["hook"],
            "style_lock": STYLE_LOCK,
            "character_lock": scenes.get("character_lock", CHARACTER_LOCK),
            "credits": {"per_clip": 10, "clips": len(out_scenes),
                        "total": 10 * len(out_scenes),
                        "free_daily": 50},
            "scenes": out_scenes}


def cmd_storyboard(args) -> int:
    board = build_storyboard(args.topic, args.llm)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "storyboard.json").write_text(json.dumps(board, indent=2))
    lines = [f"# {board['title']}", "",
             f"Topic: {board['topic']}  |  Hook: {board['hook']}  |  "
             f"Credits: {board['credits']['total']} "
             f"({board['credits']['clips']} clips x 10, free tier 50/day)", "",
             "## How to run in Google Flow",
             "1. Open Flow, sign in, New Project, model: Veo 3.1 Lite, "
             "aspect 9:16 (portrait).",
             "2. Optional but recommended: add the start-frame image as an "
             "ingredient/reference so the character stays identical.",
             "3. Paste each scene's Flow video prompt, generate, download as "
             "scene1.mp4 ... scene5.mp4 into one folder.",
             "4. Assemble: `python scripts/flow_short.py assemble "
             "--storyboard storyboard.json --clips <folder> --out <folder>`",
             "", f"**Style lock:** {board['style_lock']}", "",
             f"**Character lock:** {board['character_lock']}", "", DAILY_PLAN]
    for sc in board["scenes"]:
        lines += [f"## Scene {sc['index']} ({sc['seconds']}s) -> {sc['clip_file']}",
                  f"**Narration:** {sc['narration']}", "",
                  "**Start-frame image prompt (Nano Banana / Whisk):**",
                  f"> {sc['start_frame_prompt']}", "",
                  "**End-frame image prompt (optional):**",
                  f"> {sc['end_frame_prompt']}", "",
                  "**Flow video prompt (paste this):**",
                  f"> {sc['flow_video_prompt']}", ""]
    (args.out / "prompts.md").write_text("\n".join(lines))
    print(f"storyboard: {args.out}/storyboard.json + prompts.md "
          f"({len(board['scenes'])} scenes, {board['credits']['total']} credits)")
    return 0


# --------------------------------------------------------------- assemble ---
def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd[:8]), "...", flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if res.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {res.stderr[-1200:]}")
    return res


def duration(path: Path) -> float:
    return float(run(["ffprobe", "-v", "error", "-show_entries",
                      "format=duration", "-of", "csv=p=0",
                      str(path)]).stdout.strip())


def make_placeholders(board: dict, clips_dir: Path) -> None:
    """Labelled local test clips (start-frame image zoom) - NOT Flow output."""
    clips_dir.mkdir(parents=True, exist_ok=True)
    frames = clips_dir.parent / "start-frames"
    for sc in board["scenes"]:
        img = frames / f"scene{sc['index']}-start.webp"
        if not img.exists():
            img = frames / "scene1-start.webp"
        label = f"PLACEHOLDER SCENE {sc['index']} - NOT FLOW OUTPUT"
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(img),
             "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
             "-t", str(sc["seconds"]),
             "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,"
                    "crop=1080:1920,zoompan=z='1+0.08*on/192':d=192:s=1080x1920,"
                    f"drawtext=fontfile={ROOT}/fonts/Anton-Regular.ttf:"
                    f"text='{label}':fontsize=44:fontcolor=white:borderw=3:"
                    "x=(w-text_w)/2:y=120",
             "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-c:a", "aac", str(clips_dir / sc["clip_file"])])


def cmd_assemble(args) -> int:
    board = json.loads(args.storyboard.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    work = args.out / "work"; work.mkdir(exist_ok=True)
    if args.placeholder:
        make_placeholders(board, args.clips)
        print("PLACEHOLDER clips generated (assembly proof only)")
    clips = [args.clips / sc["clip_file"] for sc in board["scenes"]]
    missing = [str(c) for c in clips if not c.exists()]
    if missing:
        print("missing clips:", missing); return 1

    # normalise + concat video
    norm = []
    for i, clip in enumerate(clips):
        n = work / f"norm{i}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(clip),
             "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,"
                    "crop=1080:1920,fps=30,setsar=1",
             "-t", str(board["scenes"][i]["seconds"]),
             "-an", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p",
             str(n)])
        norm.append(n)
    concat = work / "concat.txt"
    concat.write_text("".join(f"file '{n.resolve()}'\n" for n in norm))
    silent = work / "silent.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
         "-i", str(concat), "-c", "copy", str(silent)])
    total = duration(silent)

    # narration words + voice (TTS per scene, or keep clip audio)
    words: list[Word] = []
    inputs, filt, cursor = [], [], 0.0
    for i, sc in enumerate(board["scenes"]):
        toks = sc["narration"].split()
        for j, tok in enumerate(toks):
            words.append(Word(tok.strip(".,!?:"),
                              cursor + sc["seconds"] * j / len(toks),
                              cursor + sc["seconds"] * (j + 1) / len(toks)))
        if args.keep_clip_audio:
            inputs += ["-i", str(clips[i])]
            delay = int(cursor * 1000)
            filt.append(f"[{i + 1}:a]aresample=48000,atrim=0:{sc['seconds']},"
                        f"adelay={delay}|{delay}[v{i}]")
        else:
            vf = work / f"voice{i}.mp3"
            if not vf.exists():
                run(["/opt/hatch/bin/tts", "speak", "--language", "en",
                     "--speed", "112", "--output", str(vf), "--text-stdin"],
                    input=sc["narration"])
            inputs += ["-i", str(vf)]
            delay = int(cursor * 1000)
            filt.append(f"[{i + 1}:a]aresample=48000,"
                        f"adelay={delay}|{delay}[v{i}]")
        cursor += sc["seconds"]
    n = len(board["scenes"])
    filt.append("".join(f"[v{i}]" for i in range(n))
                + f"amix=inputs={n}:normalize=0[voice]")
    music = (f"sine=frequency=220:duration={total:.2f},volume=0.045[m1];"
             f"sine=frequency=330:duration={total:.2f},volume=0.035[m2];"
             "[m1][m2]amix=inputs=2:normalize=0,tremolo=f=2:d=0.6[music]")
    graph = ";".join(filt + [music,
                     "[voice][music]amix=inputs=2:normalize=0,"
                     "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"])
    ass = write_ass(words, work / "captions.ass", style="hype",
                    hook=board["hook"], fx=True, outro_text="Follow for more",
                    duration=total)
    final = args.out / ("placeholder-proof.mp4" if args.placeholder
                        else "flow-short.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), *inputs,
         "-filter_complex",
         f"[0:v]subtitles={ass}:fontsdir={ROOT}/fonts,"
         f"fade=t=in:st=0:d=0.3:c=white,"
         f"fade=t=out:st={max(0, total - 0.7):.2f}:d=0.7:c=black[vout];" + graph,
         "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.2f}",
         "-c:v", "libx264", "-profile:v", "high", "-crf", "17",
         "-maxrate", "16M", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", str(final)])
    meas = subprocess.run(["ffmpeg", "-i", str(final), "-af",
                           "loudnorm=print_format=json", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', meas)
    if m and abs(-14.1 - float(m.group(1))) > 0.3:
        gain = -14.1 - float(m.group(1))
        tmp = args.out / "gain.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(final), "-c:v", "copy",
             "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false",
             "-c:a", "aac", "-b:a", "192k", str(tmp)])
        tmp.replace(final)
    run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", str(final),
         "-frames:v", "1", str(args.out / "thumbnail.jpg")])
    print(f"DONE {final} {total:.1f}s")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("storyboard")
    s.add_argument("--topic", required=True)
    s.add_argument("--llm", choices=["ollama", "gemini", "none"], default="none")
    s.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("assemble")
    a.add_argument("--storyboard", type=Path, required=True)
    a.add_argument("--clips", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--keep-clip-audio", action="store_true",
                   help="keep Veo native audio/dialogue instead of TTS")
    a.add_argument("--placeholder", action="store_true",
                   help="generate labelled local test clips first")
    args = ap.parse_args()
    return cmd_storyboard(args) if args.cmd == "storyboard" else cmd_assemble(args)


if __name__ == "__main__":
    raise SystemExit(main())
