#!/usr/bin/env bash
# Morsalin Animation Studio - Linux / macOS installer
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
[ -d .venv ] || $PY -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if [ "${WITH_WHISPER:-0}" = "1" ]; then python -m pip install -r requirements-optional.txt; fi
if [ "${NO_KOKORO:-0}" != "1" ]; then python -m studio.download_kokoro || echo "Kokoro download failed (optional)"; fi
python -m studio.doctor
echo "Start with ./launch.sh"
