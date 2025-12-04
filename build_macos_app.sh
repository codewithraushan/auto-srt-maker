#!/usr/bin/env bash
# Build script to create a macOS standalone executable using PyInstaller.
# Run this from the project root. It assumes you have a Python virtualenv
# in `venv/` containing the project's dependencies.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

if [ ! -d "venv" ]; then
  echo "Virtualenv 'venv' not found. Create one first or edit this script to use your env."
  echo "Example: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

echo "Activating venv..."
# shellcheck disable=SC1091
source venv/bin/activate

echo "Ensuring PyInstaller is installed..."
pip install --upgrade pyinstaller

echo "Running PyInstaller (this may take a while)..."
# Build a one-file windowed binary for gui.py. Name the app AutoSRT.
pyinstaller --noconfirm --onefile --windowed --name AutoSRT gui.py

echo "Build finished. The executable is in the 'dist' folder."
echo "If you used --onefile, the single executable will be 'dist/AutoSRT' (make it executable with chmod +x)."
echo "If you prefer a .app bundle, additional PyInstaller spec tweaks may be required."

echo
echo "Important notes:" 
echo "- The bundled binary still needs a working 'ffmpeg' binary on the target system."
echo "  On macOS: 'brew install ffmpeg'"
echo "- Whisper model weights will be downloaded on first run; make sure the target has internet or pre-download models."

echo "Done."
