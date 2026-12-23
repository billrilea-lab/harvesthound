#!/bin/bash
# HarvestHound by LemDev — one-button launcher for macOS.
# Double-click this file. It runs the read-only check and opens the report.
cd "$(dirname "$0")"
mkdir -p HarvestHound-Reports
python3 harvesthound.py --out HarvestHound-Reports
rc=$?
if [ $rc -ne 0 ]; then
  echo
  echo "HarvestHound did not finish (error $rc) — no report was opened, so you never see a stale one."
  echo "Keep this window open and tell LemDev what it says above."
else
  newest=$(ls -t HarvestHound-Reports/*.html 2>/dev/null | head -1)
  if [ -n "$newest" ]; then
    open "$newest"
    echo
    echo "Your report opened in the browser: $newest"
  fi
fi
echo
read -p "Press Enter to close this window..."
