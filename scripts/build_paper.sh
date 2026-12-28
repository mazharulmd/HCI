#!/usr/bin/env bash
# Copy generated tables/figures into paper/ and compile the manuscript.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/paper/generated" "$ROOT/paper/figures"
cp "$ROOT"/results/tables/*.tex "$ROOT/paper/generated/"
python3 "$ROOT/scripts/tidy_tables.py" "$ROOT"/paper/generated/*.tex   # two-line headers in wide tables
python3 "$ROOT/scripts/american_spelling.py" "$ROOT"/paper/generated/*.tex
for f in fig_tradeoff fig_curves fig_tiers fig_per_model fig_roc fig_human_sim fig_laundering fig_detector_sweep; do
  if [ -f "$ROOT/figures/$f.pdf" ]; then cp "$ROOT/figures/$f.pdf" "$ROOT/paper/figures/"; fi
done
cp "$ROOT"/figures/ui_force_dialog.png "$ROOT"/figures/ui_confirm_dialog.png "$ROOT"/figures/ui_generic_dialog.png "$ROOT/paper/figures/"
cd "$ROOT/paper"
for doc in main supplementary response_to_reviewers; do
  latexmk -pdf -interaction=nonstopmode -halt-on-error "$doc.tex" >/dev/null
  echo "built paper/$doc.pdf"
done
