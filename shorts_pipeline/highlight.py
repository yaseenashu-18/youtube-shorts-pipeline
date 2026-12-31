"""OpenShorts-style highlight ranking without a paid API.

Scores sliding transcript windows on hooks, questions, numbers, strong
opinions, emotional words, practical value and speech density. An LLM can
replace this later; the output shape (start/end/score/hook/reason) stays.
"""
from __future__ import annotations

import re

from .captions import Word
from .utils import Clip

HOOK_WORDS = {
    "secret", "mistake", "never", "always", "stop", "why", "how", "truth",
    "actually", "nobody", "everyone", "free", "money", "rich", "fail",
    "failed", "success", "best", "worst", "first", "only", "warning",
    "important", "remember", "imagine", "problem", "solution", "hack",
    "trick", "learn", "build", "built", "launched", "rejected", "selected",
    # Hinglish (roman + Devanagari)
    "bhai", "dekho", "kya", "nahi", "bahut", "mast", "dhamaka", "challenge",
    "देखो", "क्या", "नहीं", "बहुत", "मज़ा", "धमाका", "चैलेंज", "भाई", "शानदार",
}
EMOTION_WORDS = {
    "amazing", "crazy", "shocking", "love", "hate", "fear", "happy", "sad",
    "angry", "excited", "proud", "hard", "difficult", "easy", "impossible",
    "possible", "believe", "dream", "struggle", "win", "lose",
}
FILLER = {"um", "uh", "like", "you", "know", "basically", "actually", "so", "well"}


def _score_window(words: list[Word]) -> tuple[float, list[str]]:
    text = " ".join(w.text for w in words)
    lower = [re.sub(r"[^\w%]", "", w.text.lower(), flags=re.UNICODE) for w in words]
    duration = max(1.0, words[-1].end - words[0].start)
    score, reasons = 0.0, []

    hooks = sum(1 for w in lower[:12] if w in HOOK_WORDS)
    if hooks:
        score += hooks * 2.2
        reasons.append("strong opening hook")
    questions = text.count("?")
    if questions:
        score += questions * 1.8
        reasons.append("question that opens a loop")
    numbers = sum(1 for w in lower if any(c.isdigit() for c in w) or "%" in w)
    if numbers:
        score += min(numbers, 5) * 1.1
        reasons.append("specific numbers")
    emotion = sum(1 for w in lower if w in EMOTION_WORDS)
    if emotion:
        score += min(emotion, 6) * 0.8
        reasons.append("emotional peak")
    exclaims = text.count("!")
    score += exclaims * 0.7

    wps = len(words) / duration
    if 2.0 <= wps <= 3.4:
        score += 2.0
        reasons.append("good speaking pace")
    elif wps < 1.2:
        score -= 2.0

    fillers = sum(1 for w in lower if w in FILLER)
    score -= fillers * 0.25
    # Prefer a complete thought: ends with sentence punctuation.
    if re.search(r"[.!?][\"']?$", words[-1].text):
        score += 1.5
        reasons.append("complete thought")
    return score, reasons


def find_highlights(words: list[Word], *, count: int = 5, min_seconds: float = 18,
                    max_seconds: float = 58) -> list[Clip]:
    if not words:
        return []
    candidates: list[Clip] = []
    for i, first in enumerate(words):
        # Start windows at sentence-ish boundaries where possible.
        if i > 0 and not re.search(r"[.!?]$", words[i - 1].text) and i % 4 != 0:
            continue
        window: list[Word] = []
        for word in words[i:]:
            if word.end - first.start > max_seconds:
                break
            window.append(word)
            duration = word.end - first.start
            if duration >= min_seconds and re.search(r"[.!?][\"']?$", word.text):
                score, reasons = _score_window(window)
                hook = " ".join(w.text for w in window[:9]).strip(" ,")
                candidates.append(Clip(
                    start=max(0.0, first.start - 0.15),
                    end=word.end + 0.25,
                    title=hook[:70],
                    hook=hook,
                    score=round(score, 2),
                    reason=", ".join(reasons[:3]) or "clear spoken segment",
                ))
    candidates.sort(key=lambda c: c.score or 0, reverse=True)
    chosen: list[Clip] = []
    for cand in candidates:
        overlap = any(not (cand.end <= c.start or cand.start >= c.end) for c in chosen)
        if not overlap:
            chosen.append(cand)
        if len(chosen) >= count:
            break
    return sorted(chosen, key=lambda c: c.start)
