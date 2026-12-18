"""Stack long column headers of generated tables onto two lines.

Wide tables are scaled down to the text width with \\resizebox; their width comes
mostly from one-line headers such as "Laundered, CLEAR v2.1". Splitting each long
header at its middle space lets the tables be scaled less, so their numbers stay
readable. Run after the tables are copied into paper/generated (build_paper.sh).
The DOCX converter turns the stacked headers back into one line.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MIN_LEN = 9          # headers shorter than this stay on one line
OPEN = r"\begin{tabular}[b]{@{}c@{}}"
CLOSE = r"\end{tabular}"


def visible_len(cell: str) -> int:
    return len(re.sub(r"\\[a-zA-Z]+|[{}$\\]", "", cell))


def split_cell(cell: str) -> str:
    raw = cell.strip()
    if OPEN in raw or visible_len(raw) < MIN_LEN or " " not in raw or "multicolumn" in raw:
        return cell
    words = raw.split(" ")
    if any(w.startswith("$") != w.endswith("$") for w in words):   # never split inside math
        return cell
    best, cut = None, 1
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        cost = max(visible_len(a), visible_len(b))
        if best is None or cost < best:
            best, cut = cost, i
    a, b = " ".join(words[:cut]), " ".join(words[cut:])
    lead = cell[: len(cell) - len(cell.lstrip())]
    return f"{lead}{OPEN}{a}\\\\{b}{CLOSE} "


def tidy(text: str) -> str:
    out, in_head = [], False
    for line in text.split("\n"):
        if line.strip().startswith(r"\toprule"):
            in_head = True
            out.append(line)
            continue
        if line.strip().startswith(r"\midrule"):
            in_head = False
        if in_head and line.rstrip().endswith(r"\\") and "multicolumn" not in line \
                and not line.strip().startswith(r"\cmidrule"):
            body = line.rstrip()[:-2]
            cells = body.split(" & ")
            line = " & ".join(split_cell(c) for c in cells).rstrip() + r" \\"
        out.append(line)
    return "\n".join(out)


def main(paths: list[str]) -> None:
    for p in map(Path, paths):
        t = p.read_text()
        if r"\resizebox" not in t and "resizebox" not in p.name and p.stem not in FORCE:
            continue
        new = tidy(t)
        if new != t:
            p.write_text(new)


# tables that main.tex wraps in \resizebox itself
FORCE = {"published_defences", "attack_types", "laundering", "per_model"}

if __name__ == "__main__":
    main(sys.argv[1:])
