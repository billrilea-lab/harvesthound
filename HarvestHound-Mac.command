#!/bin/bash
# HarvestHound by LemDev — one-button launcher for macOS.
# Double-click this file. It runs the read-only check and opens the report.
cd "$(dirname "$0")"
mkdir -p HarvestHound-Reports
python3 harvesthound.py --out HarvestHound-Reports
newest=$(ls -t HarvestHound-Reports/*.html 2>/dev/null | head -1)
if [ -n "$newest" ]; then
  open "$newest"
  echo
  echo "Your report opened in the browser: $newest"
fi
echo
read -p "Press Enter to close this window..."
