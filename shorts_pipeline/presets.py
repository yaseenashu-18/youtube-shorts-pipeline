"""Caption presets: one-tap looks (font, case, colours, card/outline,
words-at-a-time, spoken-word marking, entrance) in the style of modern
AI clippers. Original implementation on ASS/libass with bundled OFL fonts.

Preset fields:
  font, size, case (upper|lower|asis), words (per group),
  primary, highlight (spoken word), outline colour/width,
  card (background colour or None), margin_v (position from bottom),
  entrance (pop|fade|slide|none), active_scale, pill (spoken word on a
  coloured block), italic
Colours are ASS &HAABBGGRR.
"""
from __future__ import annotations

W = "&H00FFFFFF"          # white
K = "&H00000000"          # black
YELLOW = "&H0000E6FF"     # #FFE600
GOLD = "&H0000C8FF"       # #FFC800
CYAN = "&H00FFE500"       # #00E5FF
PINK = "&H00D1B3FF"       # #FFB3D1
HOTPINK = "&H00B469FF"    # #FF69B4
GREEN = "&H0078E63C"      # #3CE678
CARD = "&H47111111"       # #111111 at ~72%
CARD85 = "&H26160B0E"     # #0E0B16 at 85%

# name: font, size, case, words, primary, highlight, outline, outline_w,
#       card, margin_v, entrance, active_scale, pill, italic
PRESETS: dict[str, tuple] = {
    # --- from the reference screenshot ---
    "lit-word":   ("Poppins", 76, "lower", 4, W, YELLOW, K, 6, None, 560, "pop", 112, False, False),
    "marquee":    ("Playfair Display", 84, "upper", 3, W, GOLD, K, 5, None, 560, "fade", 108, False, False),
    "scribble":   ("Permanent Marker", 84, "upper", 3, W, YELLOW, K, 6, None, 560, "pop", 115, False, True),
    "night-card": ("Oswald", 84, "upper", 3, W, PINK, K, 18, CARD, 560, "fade", 105, False, False),
    # --- word by word ---
    "hype":       ("Anton", 92, "upper", 3, W, K, K, 7, None, 560, "pop", 112, True, False),
    "karaoke":    ("Poppins", 80, "asis", 4, W, CYAN, K, 6, None, 560, "pop", 115, False, False),
    "crisp":      ("Inter", 74, "asis", 4, W, YELLOW, K, 5, None, 560, "fade", 105, False, False),
    "read-along": ("Inter", 72, "asis", 5, W, GREEN, K, 4, None, 560, "none", 100, False, False),
    "marker":     ("Permanent Marker", 80, "asis", 3, W, K, K, 7, None, 560, "none", 108, True, False),
    "highlight":  ("Poppins", 80, "asis", 3, W, K, K, 5, None, 560, "none", 105, True, False),
    "candy":      ("Poppins", 76, "lower", 3, W, W, HOTPINK, 6, None, 560, "pop", 118, True, False),
    "bubble":     ("Poppins", 76, "lower", 3, W, HOTPINK, "&H00C83CA0", 6, None, 560, "pop", 115, False, False),
    "boxed":      ("Inter", 76, "asis", 3, W, W, K, 16, CARD, 560, "fade", 108, True, False),
    "typewriter": ("DejaVu Sans Mono", 70, "asis", 3, W, GREEN, K, 16, CARD, 560, "none", 100, False, False),
    "lesson":     ("Poppins", 74, "lower", 4, W, K, K, 4, None, 560, "none", 105, True, False),
    # --- one word at a time ---
    "billboard":  ("Anton", 150, "upper", 1, W, YELLOW, K, 10, None, 700, "pop", 120, False, False),
    "punch":      ("Bangers", 128, "upper", 1, W, YELLOW, K, 10, None, 700, "pop", 125, False, False),
    "jelly":      ("Poppins", 120, "lower", 1, W, HOTPINK, K, 8, None, 700, "pop", 130, False, False),
    # --- bold / cinematic ---
    "tabloid":    ("Oswald", 86, "upper", 3, W, K, K, 20, "&H00000000", 560, "slide", 108, True, False),
    "breaking":   ("Anton", 84, "upper", 3, W, YELLOW, K, 18, "&H001414C8", 560, "slide", 108, False, False),
    "dark-card":  ("Montserrat", 78, "asis", 3, W, CYAN, K, 18, CARD, 560, "fade", 105, False, False),
    "late-night": ("Oswald", 84, "upper", 3, W, PINK, K, 22, CARD, 560, "fade", 105, False, False),
    "lyric-video": ("Playfair Display", 80, "asis", 5, W, GOLD, K, 4, None, 620, "fade", 105, False, True),
    # --- glow / neon ---
    "neon":       ("Montserrat", 78, "asis", 3, "&H00FFFF00", HOTPINK, K, 20, CARD85, 560, "pop", 110, False, False),
    "afterglow":  ("Russo One", 82, "upper", 3, W, CYAN, K, 6, None, 560, "pop", 112, False, False),
    "glow":       ("Montserrat", 80, "upper", 3, W, CYAN, "&H00FFE500", 8, None, 560, "fade", 110, False, False),
    "pink-overload": ("Dancing Script", 100, "lower", 3, "&H00F1E3FF", "&H0027063D", "&H00450F6B", 7, None, 560, "pop", 118, True, False),
    "handwritten": ("Dancing Script", 96, "asis", 3, W, YELLOW, K, 5, None, 560, "fade", 110, False, False),
    # --- clean / minimal ---
    "quiet":      ("Inter", 68, "asis", 4, W, YELLOW, K, 3, None, 520, "fade", 102, False, False),
    "clean":      ("Inter", 72, "asis", 4, W, CYAN, K, 4, None, 540, "fade", 105, False, False),
    "minimal":    ("Inter", 64, "lower", 4, W, W, K, 2, None, 500, "fade", 100, False, False),
    "thunder":    ("Anton", 96, "upper", 2, W, YELLOW, K, 9, None, 600, "pop", 120, False, False),
    "level-up":   ("Russo One", 88, "upper", 2, W, GREEN, K, 8, None, 600, "pop", 118, False, False),
    # --- legacy names kept working ---
    "bold-yellow": ("Anton", 96, "upper", 3, YELLOW, W, K, 8, None, 560, "pop", 112, False, False),
}

ALIASES = {"karaoke-classic": "karaoke", "punch-classic": "punch"}


def get_preset(name: str) -> tuple:
    return PRESETS[ALIASES.get(name, name if name in PRESETS else "lit-word")]


def preset_names() -> list[str]:
    return sorted(PRESETS)
