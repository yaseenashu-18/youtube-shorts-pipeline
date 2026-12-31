from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Word:
    text: str
    start: float
    end: float
    speaker: str | None = None
    score: float | None = None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def words_from_whisperx(payload: Any) -> list[Word]:
    """Normalise whisperX / faster-whisper JSON into word timings.

    Words whose alignment is missing (common for numerals) get interpolated
    timings between their aligned neighbours instead of being dropped.
    """
    segments: list[dict] = []
    if isinstance(payload, dict):
        segments = payload.get("segments") or payload.get("word_segments") or []
        if not segments and isinstance(payload.get("words"), list):
            segments = [{"words": payload["words"]}]
    elif isinstance(payload, list):
        segments = payload

    raw: list[Word] = []
    for seg in segments:
        seg_words = seg.get("words") if isinstance(seg, dict) else None
        if seg_words:
            for w in seg_words:
                text = _clean(w.get("word") or w.get("text") or "")
                if not text:
                    continue
                raw.append(Word(
                    text=text,
                    start=float(w["start"]) if w.get("start") is not None else -1.0,
                    end=float(w["end"]) if w.get("end") is not None else -1.0,
                    speaker=w.get("speaker") or seg.get("speaker"),
                    score=w.get("score"),
                ))
        elif isinstance(seg, dict) and seg.get("text"):
            # Segment-only transcript: spread words evenly across the segment.
            tokens = _clean(seg["text"]).split()
            start, end = float(seg.get("start", 0)), float(seg.get("end", 0))
            if tokens and end > start:
                step = (end - start) / len(tokens)
                for i, token in enumerate(tokens):
                    raw.append(Word(token, start + i * step, start + (i + 1) * step,
                                    speaker=seg.get("speaker")))

    # Interpolate missing timings.
    known = [i for i, w in enumerate(raw) if w.start >= 0]
    if not known:
        return []
    for i, word in enumerate(raw):
        if word.start >= 0 and word.end > word.start:
            continue
        prev = max([k for k in known if k < i], default=None)
        nxt = min([k for k in known if k > i], default=None)
        if prev is not None and nxt is not None:
            span = raw[nxt].start - raw[prev].end
            count = nxt - prev
            offset = i - prev
            word.start = raw[prev].end + span * (offset - 1) / count if count else raw[prev].end
            word.end = raw[prev].end + span * offset / count if count else raw[prev].end + 0.2
        elif prev is not None:
            word.start = raw[prev].end
            word.end = word.start + 0.25
        elif nxt is not None:
            word.end = raw[nxt].start
            word.start = max(0.0, word.end - 0.25)
        if word.end <= word.start:
            word.end = word.start + 0.12
    return sorted(raw, key=lambda w: w.start)


def words_from_youtube_json3(payload: Any) -> list[Word]:
    """YouTube auto-captions (json3) -> word timings from segment offsets."""
    words: list[Word] = []
    for event in (payload or {}).get("events", []):
        start_ms = event.get("tStartMs")
        if start_ms is None:
            continue
        for seg in event.get("segs", []):
            text = _clean(seg.get("utf8", ""))
            if not text:
                continue
            start = (start_ms + seg.get("tOffsetMs", 0)) / 1000.0
            for token in text.split():
                words.append(Word(token, start, start + 0.3))
                start += 0.3
    words.sort(key=lambda w: w.start)
    deduped: list[Word] = []
    for word in words:
        if deduped and word.text == deduped[-1].text and abs(word.start - deduped[-1].start) < 0.05:
            continue
        deduped.append(word)
    for i, word in enumerate(deduped):
        nxt = deduped[i + 1].start if i + 1 < len(deduped) else word.start + 0.35
        word.end = max(word.start + 0.08, min(nxt, word.start + 0.9))
    return deduped


def remap_words(words: list[Word], keep_ranges: list[tuple[float, float]]) -> list[Word]:
    """Map word timings from the pre-cut timeline onto the tightened timeline."""
    if not keep_ranges:
        return words
    out: list[Word] = []
    offset = 0.0
    for range_start, range_end in keep_ranges:
        for word in words:
            if range_start <= word.start < range_end:
                out.append(Word(word.text,
                                offset + (word.start - range_start),
                                offset + min(word.end, range_end) - range_start,
                                word.speaker, word.score))
        offset += range_end - range_start
    return sorted(out, key=lambda w: w.start)


def clip_words(words: list[Word], start: float, end: float) -> list[Word]:
    """Words inside [start, end], rebased so the clip starts at 0."""
    out: list[Word] = []
    for w in words:
        if w.end <= start or w.start >= end:
            continue
        out.append(Word(w.text, max(0.0, w.start - start), max(0.05, w.end - start),
                        w.speaker, w.score))
    return out


def group_words(words: list[Word], max_words: int = 3, max_chars: int = 22,
                max_gap: float = 0.55) -> list[list[Word]]:
    groups: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        candidate = current + [word]
        text = " ".join(w.text for w in candidate)
        gap = word.start - current[-1].end if current else 0.0
        speaker_change = bool(current and word.speaker and current[-1].speaker
                              and word.speaker != current[-1].speaker)
        if current and (len(candidate) > max_words or len(text) > max_chars
                        or gap > max_gap or speaker_change):
            groups.append(current)
            current = [word]
        else:
            current = candidate
        if re.search(r"[.!?]$", word.text) and len(current) >= 2:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


STYLES = {
    # name: (font, size, primary, highlight, outline, margin_v)
    # ASS colours are &HAABBGGRR, so cyan #00E5FF is written &H00FFE500.
    "karaoke": ("Arial Black", 88, "&H00FFFFFF", "&H00FFE500", "&H00000000", 430),
    "clean": ("Arial", 78, "&H00FFFFFF", "&H00FFD60A", "&H00000000", 400),
    "bold-yellow": ("Arial Black", 96, "&H0000FFFF", "&H00FFFFFF", "&H00000000", 430),
}


_HINGLISH_FIXES = {
    "ham": "hum", "hama": "hum", "haiM": "hain", "hain": "hain", "nahi": "nahi",
    "kya": "kya", "bahut": "bahut", "dhup": "dhoop", "dekh": "dekh",
    "shandar": "shandaar", "shaanadaar": "shandaar", "bhai": "bhai",
    "bhaai": "bhai", "kyaa": "kya", "mazaa": "maza", "nahin": "nahi", "a": "aa", "aa": "aa",
}


def transliterate_word(text: str) -> str:
    """One Devanagari word -> natural Hinglish (Latin only), local fallback."""
    if not re.search(r"[\u0900-\u097f]", text):
        return text
    try:
        from indic_transliteration import sanscript
        from indic_transliteration.sanscript import transliterate
        raw = transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    except Exception:
        return re.sub(r"[\u0900-\u097f]+", "", text).strip() or text
    out = (raw.replace("A", "aa").replace("I", "i").replace("U", "u")
           .replace("M", "n").replace("T", "t").replace("D", "d")
           .replace("N", "n").replace("R^i", "ri").replace("~", "")
           .replace(".n", "n").replace("Ch", "chh").replace("ch", "ch"))
    out = out.lower()
    out = re.sub(r"[^a-z0-9'\-]", "", out)
    if len(out) > 3 and out.endswith("a") and not out.endswith("aa"):
        out = out[:-1]  # schwa deletion: hama->ham, bahuta->bahut
    return _HINGLISH_FIXES.get(out, out)


def to_latin_words(words: list[Word]) -> list[Word]:
    """Caption words in Latin script only; timestamps/speakers preserved."""
    return [Word(transliterate_word(w.text), w.start, w.end, w.speaker, w.score)
            for w in words]


def _hex_to_ass(value: str) -> str:
    """#RRGGBB -> ASS &H00BBGGRR (already-ASS values pass through)."""
    value = value.strip()
    if value.startswith("&H"):
        return value
    value = value.lstrip("#")
    if len(value) == 6:
        r, g, b = value[0:2], value[2:4], value[4:6]
        return f"&H00{b}{g}{r}".upper()
    return value


def write_ass(words: list[Word], path: Path, *, style: str = "lit-word",
              hook: str = "", width: int = 1080, height: int = 1920,
              fx: bool = False, outro_text: str = "",
              duration: float = 0.0, font_override: str = "",
              color_override: str = "", highlight_override: str = "",
              words_per: int = 0, margin_v_override: int = 0) -> Path:
    """Preset-driven animated captions: one event per spoken word.

    style is a preset name from presets.PRESETS (lit-word, marquee,
    scribble, night-card, hype, karaoke, billboard, neon, ...). The
    overrides mirror the Color / Font / Layout tabs of clip editors.
    """
    from .presets import get_preset

    (font, size, case, per_group, primary, highlight, outline, outline_w,
     card, margin_v, entrance, active_scale, pill, italic) = get_preset(style)
    if font_override:
        font = font_override
    if color_override:
        primary = _hex_to_ass(color_override)
    if highlight_override:
        highlight = _hex_to_ass(highlight_override)
    if words_per:
        per_group = words_per
    if margin_v_override:
        margin_v = margin_v_override
    sample = hook + " " + " ".join(w.text for w in words[:20])
    if re.search(r"[\u0900-\u097f]", sample):
        font, size = "Noto Sans Devanagari", min(size, 80)
    border_style = 3 if card else 1
    back = card or "&H90000000"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},{size},{primary},{highlight},{outline},{back},-1,{int(italic)},0,0,100,100,1,0,{border_style},{outline_w},3,2,70,70,{margin_v},1
Style: Hook,{font},74,&H00FFFFFF,{highlight},&H00000000,&H90000000,-1,0,0,0,100,100,1,0,1,9,3,8,80,80,190,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    if hook.strip():
        hook_end = min(3.2, max(1.6, words[0].start + 2.6)) if words else 3.0
        hook_text = hook.strip().upper()
        hook_fs = 52 if len(hook_text) > 34 else 62 if len(hook_text) > 26 else 74
        lines.append(
            f"Dialogue: 1,{_ass_time(0)},{_ass_time(hook_end)},Hook,,0,0,0,,"
            + (f"{{\\fad(80,180)\\fscx55\\fscy55\\alpha&HFF&"
             f"\\t(0,240,\\fscx112\\fscy112\\alpha&H00&)}}"
             if fx else "{\\fad(120,180)\\fscx112\\fscy112}")
            + f"{{\\fs{hook_fs}}}" + _ass_escape(hook_text)
        )
    if fx and outro_text.strip() and duration > 3:
        outro_start = max(0.0, duration - 1.7)
        lines.append(
            f"Dialogue: 2,{_ass_time(outro_start)},{_ass_time(duration)},Hook,,0,0,0,,"
            "{\\an5\\pos(540,960)\\fad(200,350)\\fscx55\\fscy55\\alpha&HFF&"
            "\\t(0,280,\\fscx118\\fscy118\\alpha&H00&)}"
            + _ass_escape(outro_text.strip().upper()))
    def cased(text: str) -> str:
        return text.upper() if case == "upper" else text.lower() if case == "lower" else text

    for group in group_words(words, max_words=per_group,
                             max_chars=18 if per_group == 1 else 34):
        group_start, group_end = group[0].start, group[-1].end
        for i, active in enumerate(group):
            start = active.start
            end = group[i + 1].start if i + 1 < len(group) else group_end + 0.08
            if end <= start:
                end = start + 0.08
            enter = ""
            if i == 0 and entrance == "pop":
                enter = "{\\fscx82\\fscy82\\t(0,140,\\fscx100\\fscy100)}"
            elif i == 0 and entrance == "fade":
                enter = "{\\fad(120,0)}"
            elif i == 0 and entrance == "slide":
                y = height - margin_v
                enter = f"{{\\move(540,{y + 46},540,{y},0,160)\\fad(100,0)}}"
            parts = []
            for j, word in enumerate(group):
                text = _ass_escape(cased(word.text))
                if j == i and pill:
                    pill_colour = highlight if highlight != "&H00000000" else "&H0000E6FF"
                    parts.append(
                        f"{{\\c{highlight}\\bord16\\3c{pill_colour}"
                        f"\\fscx{active_scale}\\fscy{active_scale}}}{text}{{\\r}}")
                elif j == i:
                    parts.append(
                        f"{{\\c{highlight}\\fscx{active_scale}"
                        f"\\fscy{active_scale}}}{text}{{\\r}}")
                else:
                    parts.append(text)
            lines.append(
                f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Caption,,0,0,0,,"
                + enter + " ".join(parts)
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_srt(words: list[Word], path: Path) -> Path:
    def ts(seconds: float) -> str:
        ms = int(round(max(0.0, seconds) * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = []
    for i, group in enumerate(group_words(words, max_words=6, max_chars=42), 1):
        blocks.append(f"{i}\n{ts(group[0].start)} --> {ts(group[-1].end)}\n"
                      + " ".join(w.text for w in group))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return path


def words_to_json(words: list[Word]) -> list[dict]:
    return [{"word": w.text, "start": round(w.start, 3), "end": round(w.end, 3),
             "speaker": w.speaker, "score": w.score} for w in words]
