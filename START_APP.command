#!/bin/bash
# PCSO Lotto Analyzer - Mac launcher. Double-click this file in Finder.
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>/dev/null; then
  echo ""
  echo "  Python 3.9 or newer is needed."
  echo "  Install it from https://www.python.org/downloads/macos/ and run this file again."
  echo ""
  open "https://www.python.org/downloads/macos/"
  read -r -p "Press Return to close..."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo ""
  echo "  First run: installing what the app needs. This takes a minute and needs internet."
  echo ""
  if ! python3 -m venv .venv || ! .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt; then
    echo ""
    echo "  Setup failed. Check your internet connection and try again."
    rm -rf .venv
    read -r -p "Press Return to close..."
    exit 1
  fi
fi

.venv/bin/python server.py
