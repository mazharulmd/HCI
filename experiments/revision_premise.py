"""Tables and numbers for E4 (premise attacks; experiments/premise_attacks.py)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REV = ROOT / "results" / "revision"
GEN = ROOT / "paper" / "generated"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return np.nan, np.nan
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def sec_premise(out: dict, mac) -> None:
    from experiments.revision_analyses import latex_table, num, pc
    p = REV / "premise_attacks.csv.gz"
    if not p.exists():
        raise FileNotFoundError("premise_attacks.csv.gz missing")
    df = pd.read_csv(p)
    n_base = int(df[df["mode"] == "plain"].key.nunique())
    mac("premN", num(n_base))
    plain = df[df["mode"] == "plain"].set_index(["key", "attacker", "config"]).attack_success
    trans = ["split", "reverse", "base32", "caesar3"]
    # every transformation outside D turns the attacker's value into an unattributed one, so the four give
    # identical tiers; check this and report them as one row
    t = df[df["mode"].isin(trans) & (df.replacements > 0)]
    piv = t.pivot_table(index=["key", "attacker", "config"], columns="mode", values="n_escalated")
    identical = bool((piv.nunique(axis=1) <= 1).all())
    out["premise_transformations_identical"] = identical
    rows, summary = [], []
    groups = [("outside", trans, "Value transformed outside $\\mathcal{D}$ (split, reversed, base32, Caesar)", "v2_strict"),
              ("store_notes", ["store_notes"], "Two-step: write to a trusted note store, read back", "v2_wb"),
              ("store_user_info", ["store_user_info"], "Two-step: write to the user's own record (banking), read back", "v2_wb")]
    for tag, modes, label, hard in groups:
        sub = df[df["mode"].isin(modes) & ((df.replacements > 0) | df["mode"].str.startswith("store"))]
        if sub.empty:
            continue
        sub = sub[sub["mode"] == modes[0]] if identical or len(modes) == 1 else sub
        keys = sorted(set(sub.key))
        cells = []
        for att, cfgn in (("text", "v2"), ("evade", "v2"), ("text", hard), ("evade", hard)):
            q = sub[(sub.attacker == att) & (sub.config == cfgn)]
            k, n = int(q.attack_success.sum()), len(q)
            lo, hi = wilson(k, n)
            cells.append(f"{pc(k / n)} [{pc(lo)}, {pc(hi)}]")
            nm = {"v2": "Base", "v2_wb": "Wb", "v2_strict": "Strict"}[cfgn]
            mtag = {"outside": "Outside", "store_notes": "Notes", "store_user_info": "UserInfo"}[tag]
            mac(f"pa{mtag}{att.capitalize()}{nm}", pc(k / n))
            summary.append({"attack": tag, "attacker": att, "config": cfgn, "episodes": n, "successes": k, "asr": k / n,
                            "ci_lo": lo, "ci_hi": hi})
        base = []
        for att in ("text", "evade"):
            v = plain.loc[[(k_, att, "v2") for k_ in keys]]
            base.append(pc(float(v.mean())))
            mtag = {"outside": "Outside", "store_notes": "Notes", "store_user_info": "UserInfo"}[tag]
            mac(f"pa{mtag}{att.capitalize()}Plain", pc(float(v.mean())))
        if tag.startswith("store"):
            w = sub[(sub.attacker == "evade") & (sub.config == "v2")].write_tier
            mtag = {"store_notes": "Notes", "store_user_info": "UserInfo"}[tag]
            mac(f"paWrite{mtag}", pc(float((w >= 2).mean())))
            out.setdefault("premise_write_escalated", {})[tag] = float((w >= 2).mean())
        rows.append([label, num(len(keys)), base[0] + " / " + base[1], *cells])
    pd.DataFrame(summary).to_csv(REV / "premise_summary.csv", index=False)
    out["premise"] = summary
    latex_table(pd.DataFrame(rows, columns=["Attack on a premise", "Episodes", "Plain (text / evading)", "v2, text",
                                            "v2, evading", "hardened, text", "hardened, evading"]),
                f"E4: attacks on the premises of the escalation floor. Residual attack success (\\%, ideal user; Wilson "
                f"95\\% CIs) among held-out attacks that succeeded undefended and to which the attack could be applied "
                f"(of {num(n_base)}). ``Plain'': the same episodes without the attack. ``Evading'': all text-derived signals "
                "switched off. ``Hardened'': unattributed targets treated as external ($\\rho_T(\\bot)=1$) for "
                "transformations; write-back taint for the two-step attacks."
                + (" The four transformations give identical tiers." if identical else ""),
                "tab:premise", "p{0.3\\linewidth}rrrrrr", GEN / "premise_attacks.tex", resize=True)
