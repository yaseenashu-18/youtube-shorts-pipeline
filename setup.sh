#!/usr/bin/env bash
# Usage: ./setup.sh          core tools only (works on CPU, FFmpeg fallbacks)
#        ./setup.sh --gpu    + Demucs, resemble-enhance, whisperX, Manim
set -euo pipefail
cd "$(dirname "$0")"

command -v ffmpeg >/dev/null || {
  echo "FFmpeg is required first:"
  echo "  Ubuntu/Debian: sudo apt install ffmpeg"
  echo "  macOS:         brew install ffmpeg"
  exit 1
}
command -v python3 >/dev/null || { echo "Python 3.10+ is required."; exit 1; }

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip

if [[ "${1:-}" == "--gpu" ]]; then
  echo "Installing GPU/heavy stages (Demucs, resemble-enhance, whisperX, Manim)."
  echo "These want an NVIDIA CUDA GPU; CPU works but large-v3 will be slow."
  python -m pip install -r requirements-gpu.txt
else
  python -m pip install -r requirements.txt
fi

echo
python pipeline.py --check
echo
echo "Run:  source .venv/bin/activate"
echo "      python pipeline.py --url 'https://youtube.com/watch?v=...' --auto-clips 5"
echo "Diarization also needs: export HF_TOKEN=...  (accept pyannote terms on Hugging Face)"
