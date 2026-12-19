#!/usr/bin/env bash
# Marked-up manuscript for the revision: changes since the version the reviewers
# saw (commit 55e4a15, desk revision of 15 November 2026). Added text is
# highlighted in yellow, deleted text is small and red; changed tables are shown
# whole, old and new. Writes
#   paper/submission_ipm/Manuscript_anonymized_marked_up.pdf
# and rebuilds paper/submission_ipm/Manuscript_LaTeX_source.zip with the clean
# manuscript (main.tex) and the marked-up source (Manuscript_anonymized_marked_up.tex),
# both of which compile with pdfLaTeX + BibTeX from the zip.
# Needs latexdiff (apt-get install latexdiff). Run after scripts/build_paper.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE="${1:-55e4a15}"
NAME=Manuscript_anonymized_marked_up
OUT="$ROOT/paper/submission_ipm"
W="$(mktemp -d)"
mkdir -p "$W/old" "$OUT"
git -C "$ROOT" archive "$BASE" paper | tar -x -C "$W/old"
cp -r "$ROOT/paper/main.tex" "$ROOT/paper/references.bib" "$ROOT/paper/generated" "$ROOT/paper/figures" "$W/"
cd "$W"

# soul cannot highlight a thousands separator written as {,}; use one macro instead
# (comparison copies only; none of these occurs in math mode)
for f in main.tex generated/*.tex old/paper/main.tex old/paper/generated/*.tex; do
  [ -f "$f" ] && sed -i 's/{,}/\\numsep /g' "$f"
done
# soul must know the commands that may appear inside highlighted text
REG='\soulregister\numsep0 \soulregister\cite7 \soulregister\citep7 \soulregister\citet7'
REG="$REG"' \soulregister\ref7 \soulregister\cref7 \soulregister\Cref7 \soulregister\eqref7'
REG="$REG"' \soulregister\emph1 \soulregister\textbf1 \soulregister\textit1 \soulregister\texttt1'
REG="$REG"' \soulregister\textsc1 \soulregister\textsf1 \soulregister\tier1 \soulregister\clear0 \soulregister\mbox1'
REG="$REG $(grep -ho '\\newcommand{\\[a-zA-Z]*}' generated/numbers*.tex | sed 's/\\newcommand{\(\\[a-zA-Z]*\)}/\\soulregister\1 0/' | tr '\n' ' ')"
python3 - "$ROOT/scripts/marked_up_preamble.tex" "$REG" > preamble.tex <<'PY'
import sys
print(open(sys.argv[1]).read().replace("%%SOULREGISTER%%", sys.argv[2]), end="")
PY

latexdiff --preamble=preamble.tex --flatten --encoding=utf8 --math-markup=whole \
  --config="PICTUREENV=(?:picture|DIFnomarkup|tikzpicture|tabular|longtable)[\w\d*@]*" \
  old/paper/main.tex main.tex 2> latexdiff.log \
  | grep -v '^%DIF LATEXDIFF\|^%DIF DEL \|^%DIF ADD ' \
  | sed 's/^\\usepackage{microtype}/%\\usepackage{microtype} % off in the marked-up copy: it conflicts with the highlighting/' \
  > "$NAME.tex"
pdflatex -interaction=batchmode "$NAME.tex" >/dev/null || true
bibtex "$NAME" >/dev/null
pdflatex -interaction=batchmode "$NAME.tex" >/dev/null || true
pdflatex -interaction=batchmode "$NAME.tex" >/dev/null
if grep -q '^!' "$NAME.log"; then echo "LaTeX errors in $NAME.log" >&2; exit 1; fi
cp "$NAME.pdf" "$OUT/$NAME.pdf"

# LaTeX source zip: clean manuscript + marked-up source, the bibliography and every figure either uses
S="$W/zip"; mkdir -p "$S"
cd "$ROOT/paper"
cp --parents main.tex references.bib main.bbl generated/*.tex figures/* "$S/"
cp "$W/$NAME.tex" "$W/$NAME.bbl" "$S/"
rm -f "$OUT/Manuscript_LaTeX_source.zip"
(cd "$S" && zip -q -X -r "$OUT/Manuscript_LaTeX_source.zip" .)
echo "wrote $OUT/$NAME.pdf ($(pdfinfo "$OUT/$NAME.pdf" | awk '/Pages/{print $2}') pages) and Manuscript_LaTeX_source.zip"
