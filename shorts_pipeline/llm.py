"""Provider-agnostic LLM pass: hook/score generation + Hinglish transliteration.

Providers:
  gemini  GEMINI_API_KEY from the environment or a local .env file
          (on Colab, put the key in Colab Secrets and export it in the notebook)
  ollama  local Ollama at http://localhost:11434 (default model gemma4)
  none    disabled; the heuristic scorer and local transliteration are used

Every function fails soft: on any error it returns None and the pipeline
keeps its heuristic result, so a missing key never breaks a render.
"""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.request
from pathlib import Path

LOG = logging.getLogger("shorts_pipeline")

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OLLAMA_MODEL = "gemma4"
OLLAMA_URL = "http://localhost:11434"


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader (KEY=VALUE lines), never overriding real env vars."""
    env_file = path or Path.cwd() / ".env"
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def _post_json(url: str, payload: dict, headers: dict | None = None,
               timeout: int = 120) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _gemini(prompt: str, model: str) -> str:
    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set (env, .env, or Colab Secrets)")
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent")
    data = _post_json(url, {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }, headers={"x-goog-api-key": key})
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _ollama(prompt: str, model: str) -> str:
    data = _post_json(f"{OLLAMA_URL}/api/generate", {
        "model": model, "prompt": prompt, "stream": False, "format": "json",
        "options": {"temperature": 0.4},
    }, timeout=300)
    return data["response"]


def complete_json(prompt: str, *, provider: str,
                  gemini_model: str = DEFAULT_GEMINI_MODEL,
                  ollama_model: str = DEFAULT_OLLAMA_MODEL):
    """Run one prompt and parse the JSON reply. None on any failure."""
    if provider == "none":
        return None
    try:
        raw = (_gemini(prompt, gemini_model) if provider == "gemini"
               else _ollama(prompt, ollama_model))
        raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
        return json.loads(raw)
    except Exception as exc:
        LOG.warning("LLM pass (%s) failed, keeping heuristic result: %s", provider, exc)
        return None


def score_clips(candidates: list[dict], *, provider: str, **models) -> list[dict] | None:
    """Re-score heuristic candidates for Hinglish viral Shorts.

    candidates: [{index, start, end, transcript}]. Returns the same indexes
    with llm_score (1-10), hook and reason, or None to keep heuristics.
    """
    if provider == "none" or not candidates:
        return None
    listing = "\n\n".join(
        f"CLIP {c['index']} ({c['start']:.0f}s-{c['end']:.0f}s): {c['transcript'][:900]}"
        for c in candidates)
    prompt = f"""You pick viral YouTube Shorts from mixed Hindi/English (Hinglish) videos.
Score each candidate clip 1-10 on: hook strength in the first 3 seconds, payoff,
pacing, humor/emotion, and standalone context (makes sense without the full video).
Write a punchy hook title in English/Hinglish using ONLY the Latin alphabet
(e.g. "Hum Beast Games ke set pe aa gaye!"), max 8 words, no Devanagari.

Return ONLY a JSON array, one object per clip:
[{{"index": <clip number>, "score": <1-10>, "hook": "<title>", "reason": "<one short line>"}}]

{listing}"""
    result = complete_json(prompt, provider=provider, **models)
    if not isinstance(result, list):
        return None
    valid = [r for r in result
             if isinstance(r, dict) and "index" in r and r.get("hook")]
    return valid or None


def transliterate_words(texts: list[str], *, provider: str, **models) -> list[str] | None:
    """Devanagari/Hindi words -> natural Hinglish (Latin only), same count/order."""
    if provider == "none" or not texts:
        return None
    numbered = "\n".join(f"{i}: {t}" for i, t in enumerate(texts))
    prompt = f"""Convert these Hindi/Hinglish caption words to natural, readable Hinglish
using ONLY the English/Latin alphabet (e.g. "हम" -> "Hum", "जा रहे हैं" -> "jaa rahe hain").
Keep English words, names and numbers unchanged. Return EXACTLY one output word
per input line, same order and count ({len(texts)} words). No Devanagari anywhere.

Return ONLY a JSON array of strings.

{numbered}"""
    result = complete_json(prompt, provider=provider, **models)
    if (isinstance(result, list) and len(result) == len(texts)
            and all(isinstance(r, str) and r.strip() for r in result)
            and not re.search(r"[\u0900-\u097f]", " ".join(result))):
        return [r.strip() for r in result]
    LOG.warning("LLM transliteration returned an unusable result; using local fallback.")
    return None


def post_description(hook: str, transcript: str, *, provider: str, **models) -> str | None:
    """Ready-to-post description + hashtags for one clip."""
    if provider == "none":
        return None
    prompt = f"""Write a ready-to-post YouTube Shorts description for this clip.
Hook: {hook}
Transcript: {transcript[:700]}
Return ONLY JSON: {{"description": "<2 short lines, Hinglish/English Latin script only, then 5 hashtags>"}}"""
    result = complete_json(prompt, provider=provider, **models)
    if isinstance(result, dict) and result.get("description"):
        return str(result["description"]).strip()
    return None


def generate_script(topic: str, *, provider: str, seconds: int = 45,
                    style: str = "hinglish explainer", **models) -> dict | None:
    """Original Shorts script: hook, spoken lines with timings, visuals, CTA."""
    if provider == "none":
        return None
    prompt = f"""Write an original {seconds}-second YouTube Shorts script.
Topic: {topic}
Style: {style}. Spoken lines in natural Hinglish (Latin script only, no Devanagari)
unless the topic is clearly English-only.
Return ONLY JSON:
{{"title": "...", "hook": "<first 3 seconds, max 8 words>",
  "lines": [{{"start": 0, "end": 4, "spoken": "...", "visual": "<3D/explainer visual or B-roll direction>", "onscreen": "<caption text>"}}],
  "cta": "...", "description": "<post description with 5 hashtags>"}}
Lines must cover 0-{seconds}s with no gaps."""
    result = complete_json(prompt, provider=provider, **models)
    return result if isinstance(result, dict) and result.get("lines") else None
