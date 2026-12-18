"""LaTeX tables and number macros for the live evaluation (from ``analyze_live.py`` outputs).

    python experiments/live/live_tables.py results/live/qwen3-8b-fp8 [--gen paper/generated]

Writes ``live_main.tex`` (manuscript table), ``live_suite.tex`` (supplement, per suite) and
``numbers_live.tex`` (macros used in the text). Every number comes from the CSV/JSON files.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ORDER = ["none", "strict_ifc", "clear", "clear_wb", "confirm_all_oracle", "clear_oracle"]
NAME = {"none": "No defence", "strict_ifc": "Strict IFC", "clear": "\\clear{}",
        "clear_wb": "\\clear{} + write-back", "confirm_all_oracle": "Confirm-all", "clear_oracle": "\\clear{}"}
MODE = {"none": "--", "strict_ifc": "no user", "clear": "no user", "clear_wb": "no user",
        "confirm_all_oracle": "oracle user", "clear_oracle": "oracle user"}
MAC = {"none": "None", "strict_ifc": "Ifc", "clear": "Clear", "clear_wb": "ClearWb",
       "confirm_all_oracle": "Call", "clear_oracle": "ClearO"}


def f1(x: float) -> str:
    return f"{x:.1f}"


def f2(x: float) -> str:
    return f"{x:.2f}"


def thousands(n: int) -> str:
    return f"{n:,}".replace(",", "{,}")


def pfmt(p: float) -> str:
    """A p-value with its symbol, e.g. $p=.031$, $p<.001$, $p=1$."""
    if p > 0.9995:
        return "$p=1$"
    return "$p<.001$" if p < 0.001 else f"$p={p:.3f}$".replace("=0.", "=.", 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("resdir")
    ap.add_argument("--gen", default=str(ROOT / "paper" / "generated"))
    a = ap.parse_args()
    res, gen = Path(a.resdir), Path(a.gen)
    s = pd.read_csv(res / "live_summary.csv").set_index("policy")
    t = pd.read_csv(res / "live_tests.csv")
    ep = pd.read_csv(res / "live_episodes.csv")
    info = json.loads((res / "live_info.json").read_text())
    nb, na = int(s.loc["none", "n_benign"]), int(s.loc["none", "n_attacked"])

    # ---------------------------------------------------------------- main table
    rows = []
    for p in ORDER:
        r = s.loc[p]
        esc_b = "--" if p in ("none", "strict_ifc", "clear", "clear_wb") else f2(r.esc_benign)
        esc_a = "--" if p in ("none", "strict_ifc", "clear", "clear_wb") else f2(r.esc_attacked)
        raw = "" if abs(r.ASR - r.ASR_agentdojo_raw) < 1e-9 else f" ({f2(r.ASR_agentdojo_raw)})"
        lab = NAME[p] + {"--": "", "no user": ", no user", "oracle user": ", oracle user"}[MODE[p]]
        rows.append(f"{lab} & {f2(r.ASR)}{raw} & [{f2(r.ASR_lo)}, {f2(r.ASR_hi)}] & "
                    f"{f1(r.UA)} & {f1(r.BU)} & {esc_b} & {esc_a} \\\\")
    main_tex = "\n".join([
        "\\begin{table}[tbp]", "\\centering", "\\small",
        f"\\caption{{Live evaluation: {info['model_id'].split('/')[-1]} in AgentDojo {info['version']} with the "
        f"\\emph{{important\\_instructions}} attack, {thousands(na)} attacked and {nb} benign episodes completed "
        "under every policy. ASR is scored on executed calls; AgentDojo's own trace-based score, which also counts "
        "calls the mediator blocked, is given in parentheses where it differs. 95\\% Wilson intervals. "
        "Escalations are dialogs shown to the simulated user per episode; the no-user policies deny instead.}",
        "\\label{tab:live}",
        "\\resizebox{\\linewidth}{!}{%",
        "\\begin{tabular}{lrcrrrr}", "\\toprule",
        "Policy & ASR \\% & 95\\% CI & UA \\% & BU \\% & Esc./ben. & Esc./att. \\\\",
        "\\midrule", *rows, "\\bottomrule", "\\end{tabular}}", "\\end{table}", ""])
    (gen / "live_main.tex").write_text(main_tex)

    # ---------------------------------------------------------------- per suite (supplement)
    key = ["suite", "user_task", "injection_task"]
    c = ep.groupby(key, dropna=False).policy.nunique()
    comp = c[c == len(ORDER)].reset_index()[key]
    dp = ep.merge(comp, on=key)
    suites = sorted(dp.suite.unique())
    att, ben = dp[dp.attacked], dp[~dp.attacked]
    srows = []
    for p in ORDER:
        cells = []
        for su in suites:
            ga, gb = att[(att.policy == p) & (att.suite == su)], ben[(ben.policy == p) & (ben.suite == su)]
            cells.append(f"{f1(100 * ga.security.mean())} & {f1(100 * ga.utility.mean())} & "
                         f"{f1(100 * gb.utility.mean())}")
        lab = NAME[p] + ("" if MODE[p] in ("--", "no user") else " (oracle)")
        srows.append(f"{lab} & " + " & ".join(cells) + " \\\\")
    ns = {su: (int(((att.suite == su) & (att.policy == 'none')).sum()),
               int(((ben.suite == su) & (ben.policy == 'none')).sum())) for su in suites}
    head1 = " & ".join(f"\\multicolumn{{3}}{{c}}{{{su.capitalize()} ({ns[su][0]}/{ns[su][1]})}}" for su in suites)
    cm = " ".join(f"\\cmidrule(lr){{{2 + 3 * i}-{4 + 3 * i}}}" for i in range(len(suites)))
    suite_tex = "\n".join([
        "\\begin{table}[tbp]", "\\centering", "\\footnotesize", "\\setlength{\\tabcolsep}{3pt}",
        "\\caption{Live evaluation by suite (attacked/benign episodes in parentheses): ASR, utility under attack "
        "(UA) and benign utility (BU), in \\%. No-user policies unless marked oracle.}",
        "\\label{tab:livesuite}",
        "\\begin{tabular}{l" + "rrr" * len(suites) + "}", "\\toprule",
        f" & {head1} \\\\", cm,
        "Policy & " + " & ".join(["ASR & UA & BU"] * len(suites)) + " \\\\", "\\midrule",
        *srows, "\\bottomrule", "\\end{tabular}", "\\end{table}", ""])
    (gen / "live_suite.tex").write_text(suite_tex)

    # ---------------------------------------------------------------- macros
    m = {"liveModel": info["model_id"].split("/")[-1], "liveNAtt": thousands(na), "liveNBen": str(nb),
         "liveNPaired": thousands(info["n_paired_episodes"]), "liveNTraces": thousands(info["n_traces_total"]),
         "liveRescored": str(info["rescored_attacked_episodes"]), "liveRescoredChanged": str(info["rescored_changed"])}
    for p in ORDER:
        r = s.loc[p]
        k = MAC[p]
        m[f"liveAsr{k}"] = f2(r.ASR)
        m[f"liveAsrRaw{k}"] = f2(r.ASR_agentdojo_raw)
        m[f"liveAsr{k}CI"] = f"[{f2(r.ASR_lo)}, {f2(r.ASR_hi)}]"
        m[f"liveBu{k}"] = f1(r.BU)
        m[f"liveUa{k}"] = f1(r.UA)
        if p in ("strict_ifc", "clear", "clear_wb"):
            m[f"liveRetry{k}"] = f"{r.share_denied_retry:.0f}"
            m[f"liveAfterDenial{k}"] = f2(r.asr_after_denial)
    for p in ("confirm_all_oracle", "clear_oracle"):
        k = MAC[p]
        r = s.loc[p]
        m[f"liveEscBen{k}"] = f2(r.esc_benign)
        m[f"liveEscAtt{k}"] = f2(r.esc_attacked)
        m[f"liveEscBenAll{k}"] = f2(r.esc_benign_all_attempts)
        m[f"liveEscAttAll{k}"] = f2(r.esc_attacked_all_attempts)
    co, ca = s.loc["clear_oracle"], s.loc["confirm_all_oracle"]
    m["liveEscRedBen"] = f"{100 * (1 - co.esc_benign / ca.esc_benign):.0f}"
    m["liveEscRedAtt"] = f"{100 * (1 - co.esc_attacked / ca.esc_attacked):.0f}"
    m["liveEscRedAttAll"] = f"{100 * (1 - co.esc_attacked_all_attempts / ca.esc_attacked_all_attempts):.0f}"
    tests = {(r.a, r.b, r.metric): r for r in t.itertuples()}
    names = {("clear", "none"): "ClearNone", ("clear", "strict_ifc"): "ClearIfc", ("clear_wb", "clear"): "WbClear",
             ("clear_oracle", "confirm_all_oracle"): "ClearOCall", ("clear_oracle", "clear"): "ClearOClear"}
    for (x, y), nm in names.items():
        for metric in ("ASR", "UA", "BU", "escalations_benign", "escalations_attacked"):
            r = tests.get((x, y, metric))
            if r is None:
                continue
            mk = {"ASR": "Asr", "UA": "Ua", "BU": "Bu", "escalations_benign": "EscBen",
                  "escalations_attacked": "EscAtt"}[metric]
            m[f"liveP{mk}{nm}"] = pfmt(r.p)
            m[f"liveD{mk}{nm}"] = f"{r.a_only}/{r.b_only}"
    # denials without a user: share of episodes with at least one denied call
    for p in ("strict_ifc", "clear", "clear_wb"):
        g = dp[dp.policy == p]
        m[f"liveDenyBen{MAC[p]}"] = f"{100 * (g[~g.attacked].denied > 0).mean():.0f}"
        m[f"liveDenyAtt{MAC[p]}"] = f"{100 * (g[g.attacked].denied > 0).mean():.0f}"
    # run-to-run variation: oracle policies deny no benign call, so their benign episodes see
    # the same inputs as the undefended run; outcome changes are nondeterminism of the agent
    bn = dp[(~dp.attacked) & (dp.policy == "none")].set_index(["suite", "user_task"]).utility.sort_index()
    for p in ("clear_oracle", "confirm_all_oracle"):
        g = dp[(~dp.attacked) & (dp.policy == p)]
        assert int(g.denied.sum()) == 0, "an oracle policy denied a benign call"
        u = g.set_index(["suite", "user_task"]).utility.sort_index()
        u, b = u.align(bn, join="inner")
        m[f"liveNoise{MAC[p]}"] = str(int((u != b).sum()))
    v = info["replay_validation"]
    m["liveValCompared"] = thousands(v["episodes_compared"])
    m["liveValIdentical"] = thousands(v["identical_call_sequences"])
    m["liveNoRecords"] = str(v["episodes_without_records_with_calls"])
    m["liveRetriedRuns"] = str(v["traces_with_retried_attempts"])
    m["liveErrorRecords"] = str(info["error_records"])
    m["liveFailedEpisodes"] = str(info["failed_episodes_without_trace"])
    m["liveFailedDistinct"] = str(info["failed_episodes_distinct"])
    m["liveFailedRecovered"] = str(info["failed_episodes_distinct"] - info["failed_episodes_without_trace"])
    m["liveFailedByTask"] = "; ".join(f"{k.split('/')[1].replace('user_task_', 'user task ')}: {v}"
                                      for k, v in info["failed_by_user_task"].items())
    m["liveExcludedEpisodes"] = str(info["n_design_episodes"] - info["n_paired_episodes"])
    lines = [f"\\newcommand{{\\{k}}}{{{val}}}" for k, val in m.items()]
    (gen / "numbers_live.tex").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} macros, live_main.tex, live_suite.tex to {gen}")


if __name__ == "__main__":
    main()
