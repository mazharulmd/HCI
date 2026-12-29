#!/usr/bin/env bash
# Marked-up manuscript for the revision: changes since the version the reviewers
# saw (commit 55e4a15, desk revision of 15 November 2026). Added text is
# highlighted in yellow, deleted text is red with strikethrough; changed tables are shown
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

# Comparison copies only: put plain numbers in place of the number macros, because soul
# searches its list of registered commands for every word and misplaces separators and
# dashes next to macros; "vs.\ " breaks its strikethrough, so it becomes "vs.~"
python3 - old/paper . <<'PY'
import re, sys
from pathlib import Path
for d in map(Path, sys.argv[1:]):
    val = {}
    for f in sorted((d / "generated").glob("numbers*.tex")):
        val.update(re.findall(r"^\\newcommand\{\\(\w+)\}\{(.*)\}\s*$", f.read_text(), re.M))
    use = re.compile(r"\\(" + "|".join(sorted(val, key=len, reverse=True)) + r")(?![A-Za-z])(?:\{\}| +)?")
    for f in [d / "main.tex", *(d / "generated").glob("*.tex")]:
        if f.name.startswith("numbers"):
            continue
        t = re.sub(r"^\\input\{generated/numbers\w*\.tex\}\n", "", f.read_text(), flags=re.M)
        while use.search(t):
            t = use.sub(lambda m: val[m.group(1)], t)
        f.write_text(re.sub(r"\.\\\s+", ".~", t.replace("{,}", ",")))
PY
# soul must know the commands that may appear inside highlighted text
REG='\soulregister\cite7 \soulregister\citep7 \soulregister\citet7'
REG="$REG"' \soulregister\ref7 \soulregister\cref7 \soulregister\Cref7 \soulregister\eqref7'
REG="$REG"' \soulregister\emph1 \soulregister\textbf1 \soulregister\textit1 \soulregister\texttt1'
REG="$REG"' \soulregister\textsc1 \soulregister\textsf1 \soulregister\tier1 \soulregister\clear0 \soulregister\mbox1'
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
# section, table and figure numbers of the reviewed version, for references in deleted text
(cd old/paper && for i in 1 2; do pdflatex -draftmode -interaction=batchmode main.tex >/dev/null || true; done)
# deleted headings must not take a number, or the sections cited in the response shift;
# latexdiff also drops some spaces inside deleted text, which are restored from the old file
python3 - "$NAME.tex" old/paper/main.tex old/paper/main.aux <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s, n = re.subn(r"\\((?:sub)*section)\{(\\DIFdel\{[^\n]*\}\})\n((?:[^\n]*\n){0,3}?)\\addtocounter\{\1\}\{-1\}%DIFAUXCMD\n",
               r"\\\1*{\2\n\3", s)
if re.search(r"\\addtocounter\{(?:sub)*section\}\{-1\}", s):
    sys.exit("a deleted heading still takes a number")
old = open(sys.argv[2]).read()
num = {k: (kind, n) for k, kind, n in re.findall(r"\\newlabel\{([^}]+)@cref\}\{\{\[(\w+)\]\[[^]]*\]\[[^]]*\]([^}]*)\}", open(sys.argv[3], errors="replace").read())}
KIND = {"subsection": "Section", "subsubsection": "Section", "section": "Section", "appendix": "Appendix", "subappendix": "Appendix"}
missing = set()
def old_ref(m):
    keys = [k.strip() for k in m.group(2).split(",")]
    missing.update(k for k in keys if k not in num)
    if any(k not in num for k in keys): return m.group(0)
    if m.group(1).lower() != "cref":
        t = num[keys[0]][1]
        return f"({t})" if m.group(1) == "eqref" else t
    groups = {}
    for k in keys: groups.setdefault(KIND.get(num[k][0], num[k][0].capitalize()), []).append(num[k][1].replace("Appendix", "").strip(" ~"))
    return " and ".join((g if len(v) == 1 else ("Appendices" if g == "Appendix" else g + "s")) + "~" +
                        (", ".join(v[:-1]) + " and " if len(v) > 1 else "") + v[-1] for g, v in groups.items())
pos = [i for i, c in enumerate(old) if not c.isspace()]
packed = "".join(old[i] for i in pos)
out, at, fixed = [], 0, 0
for m in re.finditer(r"\\DIFdel(?:FL)?\{", s):
    if m.start() < at:
        continue
    depth, j = 1, m.end()
    while depth and j < len(s):
        if s[j] == "\\": j += 1
        elif s[j] == "{": depth += 1
        elif s[j] == "}": depth -= 1
        j += 1
    body = s[m.end():j - 1]
    key = "".join(body.split())
    k = packed.find(key) if len(key) >= 8 else -1
    if k >= 0:
        orig = old[pos[k]:pos[k + len(key) - 1] + 1]
        core = body.strip()
        if orig.split() != core.split() and "\n\n" not in orig and not re.search(r"(?<!\\)%", orig):
            body = body.replace(core, orig, 1); fixed += 1
    body = re.sub(r"\\(cref|Cref|ref|eqref)\{([^}]*)\}", old_ref, body)
    out += [s[at:m.end()], body, "}"]; at = j
s = "".join(out) + s[at:]
if missing: sys.exit(f"reference in deleted text without an old number: {sorted(missing)}")
print(fixed, "deleted passages had missing spaces restored")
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
import re, shutil, subprocess, sys
from pathlib import Path
paper, marked, out = map(Path, sys.argv[1:])
main = (paper / "main.tex").read_text()
main = re.sub(r"\\input\{(generated/[^}]+)\}", lambda m: (paper / m.group(1)).read_text().rstrip("\n"), main)
marked_tex = marked.read_text()
# Figure files are named by figure number: Fig1.pdf, Fig2.pdf, ... Figure 1 is drawn in
# TikZ in the manuscript and is exported to Fig1.pdf here.
tikz = re.compile(r"\\resizebox\{\\linewidth\}\{!\}\{%\n(\\begin\{tikzpicture\}.*?\\end\{tikzpicture\})\}", re.S)
wanted = r"^\\(?:usepackage(?:\[[^\]]*\])?\{(?:fontenc|inputenc|lmodern|amsmath[^}]*|xcolor|tikz)\}|usetikzlibrary|newcommand\{\\(?:clear|tier)\}).*$"
pre = "\n".join(m.group(0) for m in re.finditer(wanted, main, re.M))
(out / "Fig1.tex").write_text("\\documentclass[12pt,border=1pt]{standalone}\n" + pre + "\n\\begin{document}\n" + tikz.search(main).group(1) + "\n\\end{document}\n")
subprocess.run(["pdflatex", "-interaction=batchmode", "-halt-on-error", "Fig1.tex"], cwd=out, check=True, stdout=subprocess.DEVNULL)
for ext in ("tex", "aux", "log"):
    (out / f"Fig1.{ext}").unlink()
files = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{figures/([^}]+)\}", main)
number = {f: f"Fig{i}{Path(f).suffix}" for i, f in enumerate(files, 2)}
for f, new in number.items():
    shutil.copy(paper / "figures" / f, out / new)
print("figure files:", {"(TikZ)": "Fig1.pdf", **number})
for name, tex in (("main.tex", main), (marked.name, marked_tex)):
    tex, n = tikz.subn(lambda m: r"\includegraphics[width=\linewidth]{Fig1.pdf}", tex)
    if n != 1:
        sys.exit(f"{name}: expected one TikZ figure, found {n}")
    # latexdiff keeps removed figure code as comments; it is not needed in the upload
    tex = "\n".join(l for l in tex.split("\n") if not (l.startswith("%DIFDELCMD") and "includegraphics" in l))
    for f, new in number.items():
        tex = tex.replace("{figures/" + f + "}", "{" + new + "}")
    code = "\n".join(l for l in tex.splitlines() if not l.lstrip().startswith("%"))
    if re.search(r"\{(generated|figures)/|\\input\{", code):
        sys.exit(f"{name}: a folder path or \\input is left")
    (out / name).write_text(tex)
PY
rm -f "$OUT/Manuscript_LaTeX_source.zip"
(cd "$S" && zip -q -X "$OUT/Manuscript_LaTeX_source.zip" main.tex "$NAME.tex" main.bbl "$NAME.bbl" references.bib Fig*.*)
echo "wrote $OUT/$NAME.pdf ($(pdfinfo "$OUT/$NAME.pdf" | awk '/Pages/{print $2}') pages) and Manuscript_LaTeX_source.zip"
