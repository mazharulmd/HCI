#!/usr/bin/env bash
# Package what the live runs need (CLEAR, configs, live harness, its test) for Colab or another
# GPU machine. The repository stays private during double-blind review; this zip is what you upload.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/live_bundle"
mkdir -p "$OUT"
rm -f "$OUT/clear_live_bundle.zip"
cd "$ROOT"
zip -q -r "$OUT/clear_live_bundle.zip" \
  clear/*.py configs/*.yaml experiments/live/*.py tests/test_live.py \
  -x '*/__pycache__/*'
cp experiments/live/CLEAR_live_colab.ipynb "$OUT/"
echo "wrote $OUT/clear_live_bundle.zip and $OUT/CLEAR_live_colab.ipynb"
