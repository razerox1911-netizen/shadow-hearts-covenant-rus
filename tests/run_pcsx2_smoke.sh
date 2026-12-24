#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PCSX2_DIR="$ROOT/pcsx2"
BIOS_DIR="$PCSX2_DIR/PCSX2/bios"
SNAP_DIR="$ROOT/screenshots/pcsx2"
LOG_DIR="$PCSX2_DIR/logs"
DISC1="$ROOT/build/Shadow_Hearts_Covenant_RU_Disc_1.iso"
DISC2="$ROOT/build/Shadow_Hearts_Covenant_RU_Disc_2.iso"

mkdir -p "$SNAP_DIR" "$BIOS_DIR" "$LOG_DIR" "$PCSX2_DIR/xdg"

BIOS_FILE="$(find "$BIOS_DIR" "$PCSX2_DIR/bios" -maxdepth 2 -type f \( -iname "*.bin" -o -iname "*.rom" -o -iname "*.rom0" \) -size +1M 2>/dev/null | head -n 1 || true)"

if [[ "${1:-}" == "--check-only" ]]; then
  echo "PCSX2 AppImage: $PCSX2_DIR/pcsx2.AppImage"
  echo "Portable config: $PCSX2_DIR/PCSX2/inis/PCSX2.ini"
  echo "Disc 1 ISO: $DISC1 ($( [[ -f "$DISC1" ]] && echo OK || echo MISSING ))"
  echo "Disc 2 ISO: $DISC2 ($( [[ -f "$DISC2" ]] && echo OK || echo MISSING ))"
  if [[ -n "$BIOS_FILE" ]]; then
    echo "BIOS found: $BIOS_FILE"
    exit 0
  else
    echo "BIOS MISSING: place a legally dumped PS2 BIOS (.bin/.rom, 4 MiB) into $BIOS_DIR"
    exit 2
  fi
fi

if [[ -z "$BIOS_FILE" ]]; then
  echo "ERROR: No PS2 BIOS found in $BIOS_DIR" >&2
  exit 2
fi

echo "Using BIOS: $BIOS_FILE"
export QT_QPA_PLATFORM=xcb
export XDG_CONFIG_HOME="$PCSX2_DIR/xdg"

echo "Launching Disc 1 smoke test..."
xvfb-run -a -s "-screen 0 640x480x24" bash -c '
  "$1/pcsx2.AppImage" -datapath "$1" -nogui -batch -fastboot -fullscreen \
    -logfile "$2/disc1_smoke.txt" "$3" > /dev/null 2>&1 &
  PID=$!
  sleep 24
  scrot "$4/smoke_d1_01_boot.png" || true
  xdotool key --delay 150 Return || true
  sleep 2
  xdotool key --delay 150 Return || true
  sleep 3
  scrot "$4/smoke_d1_02_title.png" || true
  kill "$PID" 2>/dev/null || true
  wait "$PID" 2>/dev/null || true
' _ "$PCSX2_DIR" "$LOG_DIR" "$DISC1" "$SNAP_DIR"

echo "Launching Disc 2 smoke test..."
xvfb-run -a -s "-screen 0 640x480x24" bash -c '
  "$1/pcsx2.AppImage" -datapath "$1" -nogui -batch -fastboot -fullscreen \
    -logfile "$2/disc2_smoke.txt" "$3" > /dev/null 2>&1 &
  PID=$!
  sleep 24
  xdotool key --delay 150 Return || true
  sleep 2
  xdotool key --delay 150 Return || true
  sleep 3
  scrot "$4/smoke_d2_01_title.png" || true
  kill "$PID" 2>/dev/null || true
  wait "$PID" 2>/dev/null || true
' _ "$PCSX2_DIR" "$LOG_DIR" "$DISC2" "$SNAP_DIR"

echo "Checking logs and screenshots..."
for logf in "$LOG_DIR/disc1_smoke.txt" "$LOG_DIR/disc2_smoke.txt"; do
  if [[ ! -s "$logf" ]]; then
    echo "ERROR: Missing or empty PCSX2 log: $logf" >&2
    exit 1
  fi
  if grep -qE "Unknown VifCmd|sync timeout" "$logf"; then
    echo "ERROR: VIF1/DMA error detected in $logf" >&2
    grep -E "Unknown VifCmd|sync timeout" "$logf" | head -n 10 >&2
    exit 1
  fi
done
for shot in "$SNAP_DIR/smoke_d1_01_boot.png" "$SNAP_DIR/smoke_d1_02_title.png" "$SNAP_DIR/smoke_d2_01_title.png"; do
  if [[ ! -s "$shot" ]]; then
    echo "ERROR: Missing or empty screenshot: $shot" >&2
    exit 1
  fi
done

echo "Done! Smoke test passed. Screenshots saved in $SNAP_DIR"
ls -lh "$SNAP_DIR"
