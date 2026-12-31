from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

LOG = logging.getLogger("shorts_pipeline")


class PipelineError(RuntimeError):
    """A stage failed in a way the user can act on."""


@dataclass(frozen=True)
class Clip:
    start: float
    end: float
    title: str = ""
    hook: str = ""
    score: float | None = None
    reason: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def shifted(self, offset: float) -> "Clip":
        return Clip(self.start + offset, self.end + offset, self.title, self.hook, self.score, self.reason)


def parse_time(value: str | float | int | None) -> float | None:
    """Parse seconds, MM:SS or HH:MM:SS into seconds."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower().removesuffix("s")
    if ":" not in text:
        return float(text)
    parts = [float(p) for p in text.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Invalid time value: {value!r} (use seconds, MM:SS or HH:MM:SS)")


def slugify(text: str, fallback: str = "clip") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:60].strip("-") or fallback)


def which(*names: str) -> str | None:
    # Also look beside the running interpreter so .venv/bin tools are found
    # even when the venv has not been activated.
    venv_bin = Path(sys.executable).parent
    for name in names:
        found = shutil.which(name)
        if found:
            return found
        candidate = venv_bin / name
        if candidate.exists():
            return str(candidate)
    return None


def python_module_available(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


def tool_command(binary_names: Sequence[str], module: str | None = None) -> list[str] | None:
    binary = which(*binary_names)
    if binary:
        return [binary]
    if module and python_module_available(module):
        return [sys.executable, "-m", module]
    return None


def run(cmd: Sequence[str], *, cwd: Path | None = None, check: bool = True,
        capture: bool = False, dry_run: bool = False) -> subprocess.CompletedProcess[str]:
    printable = " ".join(str(c) for c in cmd)
    LOG.info("$ %s", printable)
    if dry_run:
        return subprocess.CompletedProcess(list(cmd), 0, "", "")
    proc = subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )
    if check and proc.returncode != 0:
        tail = ""
        if capture and proc.stderr:
            tail = "\n" + "\n".join(proc.stderr.strip().splitlines()[-25:])
        raise PipelineError(f"Command failed ({proc.returncode}): {printable}{tail}")
    return proc


def ffprobe_json(path: Path) -> dict:
    proc = run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        capture=True,
    )
    return json.loads(proc.stdout or "{}")


def media_duration(path: Path) -> float:
    data = ffprobe_json(path)
    try:
        return float(data["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        for stream in data.get("streams", []):
            if stream.get("duration"):
                return float(stream["duration"])
    raise PipelineError(f"Could not read duration of {path}")


def video_size(path: Path) -> tuple[int, int]:
    for stream in ffprobe_json(path).get("streams", []):
        if stream.get("codec_type") == "video":
            return int(stream["width"]), int(stream["height"])
    raise PipelineError(f"No video stream in {path}")


def write_json(path: Path, payload: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_dirs(paths: Iterable[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)
