#!/usr/bin/env bash
# Marked-up manuscript for the revision: changes since the version the reviewers
# saw (commit 55e4a15, desk revision of 15 November 2026). Added text is blue,
# deleted text small and red; changed tables are shown whole, old and new.
# Needs latexdiff (apt-get install latexdiff). Run after scripts/build_paper.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE="${1:-55e4a15}"
W="$(mktemp -d)"
mkdir -p "$W/old"
git -C "$ROOT" archive "$BASE" paper | tar -x -C "$W/old"
cp -r "$ROOT/paper/main.tex" "$ROOT/paper/references.bib" "$ROOT/paper/generated" "$ROOT/paper/figures" "$W/"
cd "$W"
latexdiff -t CFONT --flatten --encoding=utf8 --math-markup=whole \
  --config="PICTUREENV=(?:picture|DIFnomarkup|tikzpicture|tabular|longtable)[\w\d*@]*" \
  old/paper/main.tex main.tex > diff.tex 2> latexdiff.log
pdflatex -interaction=batchmode diff.tex >/dev/null || true
bibtex diff >/dev/null
pdflatex -interaction=batchmode diff.tex >/dev/null || true
pdflatex -interaction=batchmode diff.tex >/dev/null
mkdir -p "$ROOT/paper/submission_ipm"
cp diff.pdf "$ROOT/paper/submission_ipm/Manuscript_anonymized_marked_up.pdf"
echo "wrote paper/submission_ipm/Manuscript_anonymized_marked_up.pdf ($(pdfinfo diff.pdf | awk '/Pages/{print $2}') pages)"
