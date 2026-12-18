"""Convert the anonymised response to the reviewers to DOCX.

    python scripts/response_to_docx.py --out paper/submission_ipm/Response_to_reviewers.docx

Build the PDFs first (scripts/build_paper.sh): section, table and figure numbers of the
manuscript and supplement are read from paper/main.aux and paper/supplementary.aux, exactly as
xr-hyper does for the PDF. Reviewer comments are set as indented italic quotations, and the
document properties carry no author name.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from latex_to_docx import simple_math  # noqa: E402  (same plain-text rendering of simple math as the manuscript)

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"

LUA = r"""
-- reviewer comments: italic, as in the PDF
function BlockQuote(b)
  return pandoc.walk_block(b, {
    Para = function(p) return pandoc.Para({pandoc.Emph(p.content)}) end,
    Plain = function(p) return pandoc.Plain({pandoc.Emph(p.content)}) end,
  })
end
"""


def labels(aux: Path) -> dict[str, str]:
    out = {}
    for m in re.finditer(r"\\newlabel\{([^}]+)\}\{\{([^}]*)\}", aux.read_text(errors="ignore")):
        out[m.group(1)] = m.group(2)
    return out


def inline_inputs(tex: str) -> str:
    return re.sub(r"\\input\{([^}]+)\}", lambda m: (PAPER / (m.group(1) if m.group(1).endswith(".tex")
                                                              else m.group(1) + ".tex")).read_text(), tex)


def convert(tex: str) -> str:
    mlab, slab = labels(PAPER / "main.aux"), labels(PAPER / "supplementary.aux")

    def ref(m, table, prefix):
        key = m.group(1)
        if key not in table:
            raise SystemExit(f"unresolved reference {prefix}{key}: build the PDFs first")
        return table[key]
    tex = re.sub(r"\\mref\{([^}]+)\}", lambda m: ref(m, mlab, "M-"), tex)
    tex = re.sub(r"\\sref\{([^}]+)\}", lambda m: "S" + ref(m, slab, "S-").lstrip("S"), tex)
    # preamble: keep the macro definitions (pandoc expands them), drop the layout
    head, body = tex.split("\\begin{document}", 1)
    defs = "\n".join(simple_math(l) for l in head.splitlines() if l.startswith("\\newcommand") and "ref}" not in l
                      and "\\resp" not in l and "\\tier" not in l)
    body = body.replace("\\end{document}", "")
    body = re.sub(r"\\begin\{comment\}", r"\\begin{quote}", body)
    body = re.sub(r"\\end\{comment\}", r"\\end{quote}", body)
    body = body.replace("\\resp", "\n\n\\textbf{Response.} ")
    body = re.sub(r"\\tier\{([^}]*)\}", r"\\textsf{\1}", body)
    # inline math as text where it is simple (p-values, N = 356, d'), so every Word viewer shows it
    body = re.sub(r"\\\((.*?)\\\)", lambda m: "$" + m.group(1) + "$", body)
    body = body.replace("\\text{prov}", "prov").replace("\\{", "{").replace("\\}", "}")
    body = re.sub(r"\$\\Delta d_\{prov\}\\in\{-0\.5,-0\.25\}\$", lambda _: "$\\Delta d_{prov}$ ∈ \\{−0.5, −0.25\\}", body)
    body = simple_math(body)
    body = body.replace("\\LaTeX{}", "LaTeX").replace("\\LaTeX", "LaTeX")
    body = re.sub(r"\\begin\{center\}(.*?)\\end\{center\}",
                  lambda m: m.group(1).replace("\\\\[4pt]", "\n\n").replace("\\\\", "\n\n")
                  .replace("{\\Large Response to the reviewers}", "\\section*{Response to the reviewers}"),
                  body, flags=re.S)
    body = re.sub(r"\\begin\{(itemize|enumerate)\}\[[^\]]*\]", r"\\begin{\1}", body)
    body = re.sub(r"\\(par|noindent|medskip|smallskip)\b\s*", "\n", body)
    return "\\documentclass{article}\n" + defs + "\n\\begin{document}\n" + body + "\n\\end{document}\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(PAPER / "submission_ipm" / "Response_to_reviewers.docx"))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    tex = convert(inline_inputs((PAPER / "response_to_reviewers.tex").read_text()))
    left = sorted(set(re.findall(r"\\(?:mref|sref|ref|cref|Cref)\{", tex)))
    if left:
        raise SystemExit(f"unresolved commands left: {left}")
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        (work / "flat.tex").write_text(tex)
        (work / "italic_quotes.lua").write_text(LUA)
        subprocess.run(["pandoc", "flat.tex", "-f", "latex", "-t", "docx", "--lua-filter", "italic_quotes.lua",
                        "-M", "title=", "-M", "author=", "-o", str(out)], cwd=work, check=True)
    with zipfile.ZipFile(out) as z:
        core = z.read("docProps/core.xml").decode()
    assert re.search(r"<dc:creator>\s*</dc:creator>|<dc:creator/>", core) or "dc:creator" not in core, core
    print("wrote", out)


if __name__ == "__main__":
    main()
