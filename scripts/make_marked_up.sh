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

# soul cannot highlight a thousands separator written as {,}; use one macro
# instead, and the same for the dash in a range of two number macros, which it misplaces
# (comparison copies only; none of these occurs in math mode)
for f in main.tex generated/*.tex old/paper/main.tex old/paper/generated/*.tex; do
  [ -f "$f" ] && sed -i -e 's/{,}/\\numsep /g' -e 's/\([A-Za-z]\)--\\/\1\\rngdash \\/g' "$f"
done
# soul must know the commands that may appear inside highlighted text
REG='\soulregister\numsep0 \soulregister\rngdash0 \soulregister\cite7 \soulregister\citep7 \soulregister\citet7'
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
# deleted headings must not take a number, or the sections cited in the response shift
python3 - "$NAME.tex" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s, n = re.subn(r"\\((?:sub)*section)\{(\\DIFdel\{[^\n]*\}\})\n((?:[^\n]*\n){0,3}?)\\addtocounter\{\1\}\{-1\}%DIFAUXCMD\n",
               r"\\\1*{\2\n\3", s)
if re.search(r"\\addtocounter\{(?:sub)*section\}\{-1\}", s):
    sys.exit("a deleted heading still takes a number")
open(p, "w").write(s); print(n, "deleted headings unnumbered")
PY
pdflatex -interaction=batchmode "$NAME.tex" >/dev/null || true
bibtex "$NAME" >/dev/null
pdflatex -interaction=batchmode "$NAME.tex" >/dev/null || true
pdflatex -interaction=batchmode "$NAME.tex" >/dev/null
if grep -q '^!' "$NAME.log"; then echo "LaTeX errors in $NAME.log" >&2; exit 1; fi
python3 - "$ROOT/paper/main.aux" "$NAME.aux" <<'PY'
import re, sys
clean, marked = (dict(re.findall(r"\\newlabel\{([^}@]+)\}\{\{([^}]*)\}", open(f, errors="replace").read())) for f in sys.argv[1:])
bad = [(k, v, marked.get(k)) for k, v in clean.items() if marked.get(k) != v]
if bad: sys.exit(f"numbering differs from the clean manuscript: {bad}")
print(len(clean), "section, table, figure and equation numbers match the clean manuscript")
PY
cp "$NAME.pdf" "$OUT/$NAME.pdf"

# LaTeX source zip: clean manuscript + marked-up source, the bibliography and every figure either uses
S="$W/zip"; mkdir -p "$S"
cd "$ROOT/paper"
# Editorial Manager cannot process LaTeX in subfolders, so the zip is flat and
# generated/*.tex is merged into main.tex (latexdiff --flatten did so for the marked-up copy)
cp references.bib main.bbl "$S/"
cp "$W/$NAME.bbl" "$S/"
python3 - "$ROOT/paper" "$W/$NAME.tex" "$S" <<'PY'
import re, shutil, sys
from pathlib import Path
paper, marked, out = map(Path, sys.argv[1:])
main = (paper / "main.tex").read_text()
main = re.sub(r"\\input\{(generated/[^}]+)\}", lambda m: (paper / m.group(1)).read_text().rstrip("\n"), main)
for name, tex in (("main.tex", main), (marked.name, marked.read_text())):
    for fig in set(re.findall(r"\{figures/([^}]+)\}", tex)):
        shutil.copy(paper / "figures" / fig, out / fig)
    tex = tex.replace("{figures/", "{")
    code = "\n".join(l for l in tex.splitlines() if not l.lstrip().startswith("%"))
    if re.search(r"\{(generated|figures)/|\\input\{", code):
        sys.exit(f"{name}: a folder path or \\input is left")
    (out / name).write_text(tex)
PY
rm -f "$OUT/Manuscript_LaTeX_source.zip"
(cd "$S" && zip -q -X "$OUT/Manuscript_LaTeX_source.zip" main.tex "$NAME.tex" main.bbl "$NAME.bbl" references.bib *.pdf *.png)
echo "wrote $OUT/$NAME.pdf ($(pdfinfo "$OUT/$NAME.pdf" | awk '/Pages/{print $2}') pages) and Manuscript_LaTeX_source.zip"
