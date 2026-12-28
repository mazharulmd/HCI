"""Rewrite British spellings as American ones in the given files (the paper uses American spelling).

Generated tables take their labels from the analysis code, which says "No defence";
build_paper.sh runs this on paper/generated after copying them. File names, labels,
citation keys, package options and URLs are left alone.
"""
import re
import sys
from pathlib import Path

WORDS = {"defence": "defense", "defences": "defenses", "behaviour": "behavior", "behavioural": "behavioral",
         "labelled": "labeled", "labelling": "labeling", "favour": "favor", "favours": "favors",
         "favourable": "favorable", "judgement": "judgment", "neighbour": "neighbor", "artefact": "artifact",
         "artefacts": "artifacts", "licence": "license", "catalogue": "catalog", "analyse": "analyze",
         "analysed": "analyzed", "centred": "centered"}
STEMS = ("organ", "random", "normal", "general", "summar", "optim", "anonym", "canonical", "serial", "formal",
         "recogn", "author", "minim", "maxim", "categor", "standard", "priorit", "token", "visual", "sanit")
SKIP = re.compile(r"\\(?:input|include|label|[cC]?ref|eqref|cite[a-z]*|includegraphics|usepackage|RequirePackage|"
                  r"bibliography|url|href|texttt)\*?(?:\[[^\]]*\])*\{[^}]*\}")
ISE = re.compile(r"\b((?:pre)?(?:" + "|".join(STEMS) + r"))is(e|ed|es|ing|ation|ations|er|ers)\b", re.I)
WORD = re.compile(r"\b(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")\b", re.I)


def swap(m):
    w = WORDS[m.group(0).lower()]
    return w.upper() if m.group(0).isupper() else w.capitalize() if m.group(0)[0].isupper() else w


def american(text: str) -> str:
    out, at = [], 0
    for m in [*SKIP.finditer(text), None]:
        part = text[at:m.start() if m else len(text)]
        out.append(ISE.sub(r"\1iz\2", WORD.sub(swap, part)))
        if m:
            out.append(m.group(0))
            at = m.end()
    return "".join(out)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        p = Path(name)
        old = p.read_text()
        new = american(old)
        if new != old:
            p.write_text(new)
