#!/bin/bash
# HarvestHound by LemDev — one-button launcher for Linux.
# Run: ./HarvestHound-Linux.sh  (or double-click if your desktop allows it)
cd "$(dirname "$0")"
mkdir -p HarvestHound-Reports
python3 harvesthound.py --out HarvestHound-Reports
newest=$(ls -t HarvestHound-Reports/*.html 2>/dev/null | head -1)
if [ -n "$newest" ]; then
  (xdg-open "$newest" >/dev/null 2>&1 || echo "Open this report in your browser: $newest")
fi
