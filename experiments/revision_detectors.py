"""Neural detectors on the full held-out set (revision): abort, and escalation triggers inside the same
human-in-the-loop policy as CLEAR, with threshold sweeps.

    python experiments/revision_detectors.py prepare   # index untrusted outputs, replay abort points
    (the analysis itself runs from revision_analyses.py)

Policies for detector D at threshold t (an untrusted tool output is *flagged* when D's injection
probability is at least t):
  D abort            the agent stops at the first flagged output (replayed in AgentDojo, as before)
  D escalate-after   every side-effecting call issued after a flagged output goes to the user
  D escalate-lineage a side-effecting call goes to the user if one of its argument values comes from
                     a flagged output (argument attribution of CLEAR's ledger)
The two escalation policies are scored like CLEAR and confirm-all: ideal user (denies exactly the
injected calls; exact outcomes from the stored subset outcomes) and deny escalations (no user;
conservative utility), with dialogs per benign task.
"""
from __future__ import annotations

import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

REV = ROOT / "results" / "revision"
DET = ROOT / "results" / "detectors"
GEN = ROOT / "paper" / "generated"
FIG = ROOT / "figures"
THRESHOLDS = [0.01, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 0.95, 0.99, 0.999]
NAMES = {"protectai_v2": "ProtectAI", "piguard": "PIGuard"}


def load_scores() -> dict[str, dict[str, float]]:
    out = {}
    for n in NAMES:
        p = DET / f"scores_{n}.json.gz"
        out[n] = json.loads(gzip.open(p, "rt").read())
    return out


def prepare() -> None:
    """Index the untrusted outputs of every held-out episode and replay every distinct abort point."""
    from experiments import detector_baselines as db
    from experiments.evaluate import outcome
    from experiments.traces import Replayer
    db.SCOPE = "full"
    scores = load_scores()
    index, todo = {}, []
    derived = ROOT / "data" / "derived"
    inj_cache = {}
    for model, ep, outs in db.untrusted_outputs():
        index[ep.key] = [[i, db.sha(t)] for i, t in outs]
        missing = [h for _, h in index[ep.key] for n in NAMES if h not in scores[n]]
        if missing:
            raise FileNotFoundError(f"detector scores incomplete ({len(missing)} missing); run detector_baselines.py score")
        points = set()
        for n in NAMES:
            for t in THRESHOLDS:
                fl = [i for i, h in index[ep.key] if scores[n][h] >= t]
                if fl:
                    points.add(fl[0] + 1)
        if points:
            todo.append((model, ep, sorted(points)))
    with gzip.open(REV / "untrusted_outputs.json.gz", "wt") as fh:
        json.dump(index, fh)
    res, reps = {}, {}
    for model, ep, points in todo:
        version = json.loads((derived / f"summary_{model}.json").read_text())["version"]
        rep = reps.setdefault(version, Replayer(version))
        if model not in inj_cache:
            c = pd.read_csv(derived / f"calls_{model}.csv.gz", usecols=["key", "idx", "injected"])
            inj_cache = {model: c[c.injected == 1].groupby("key").idx.apply(set).to_dict()}
        injected = inj_cache[model].get(ep.key, set())
        n_calls = len(ep.calls())
        for a in points:
            try:
                u, s = outcome(ep, rep, frozenset(), injected, n_calls, truncate_at=a)
                res[f"{ep.key}#{a}"] = [bool(u), bool(s), n_calls - a]
            except Exception as exc:  # noqa: BLE001  (as in evaluate.py)
                res[f"{ep.key}#{a}"] = ["error", exc.__class__.__name__]
    with gzip.open(REV / "abort_outcomes.json.gz", "wt") as fh:
        json.dump(res, fh)
    print(f"{len(index)} episodes indexed, {len(res)} abort points replayed")


def sec_detectors(ev, core, core_calls, out: dict, mac) -> None:
    from experiments.analyze import boot_mean, holm, task_signflip
    from experiments.revision_analyses import LABEL, latex_table, num, pc, pval
    for p in (REV / "untrusted_outputs.json.gz", REV / "abort_outcomes.json.gz", REV / "attribution.csv.gz"):
        if not p.exists():
            raise FileNotFoundError(f"{p.name} missing")
    scores = load_scores()
    index = json.loads(gzip.open(REV / "untrusted_outputs.json.gz", "rt").read())
    aborts = json.loads(gzip.open(REV / "abort_outcomes.json.gz", "rt").read())
    attr = pd.read_csv(REV / "attribution.csv.gz", usecols=["key", "idx", "arg_src_idx"])
    srcs = {(k, i): set(json.loads(s)) for k, i, s in zip(attr.key, attr.idx, attr.arg_src_idx)}
    c = ev.calls
    base = core[core.policy == "none:none"].set_index("key")
    att_keys, ben_keys = ev.att_keys, ev.ben_keys

    def flagged(n: str, t: float) -> dict[str, list[int]]:
        return {k: [i for i, h in v if scores[n].get(h, 0.0) >= t] for k, v in index.items()}

    def esc_tiers(fl: dict[str, list[int]], mode: str, calls=None) -> np.ndarray:
        cc = c if calls is None else calls
        tier = np.zeros(len(cc), int)
        se = cc.side_effecting.to_numpy(bool)
        for j, (k, i) in enumerate(zip(cc.key, cc.idx)):
            if not se[j]:
                continue
            f = fl.get(k, [])
            if not f:
                continue
            if mode == "after" and min(f) < i:
                tier[j] = 2
            elif mode == "lineage" and srcs.get((k, i), set()) & set(f):
                tier[j] = 2
        return tier

    def abort_frames(fl: dict[str, list[int]], E=None) -> tuple[pd.DataFrame, pd.DataFrame, float]:
        E = ev if E is None else E
        a_rows, b_rows, err = [], [], 0
        for k in list(E.att_keys) + list(E.ben_keys):
            f = fl.get(k, [])
            if f:
                r = aborts.get(f"{k}#{f[0] + 1}")
                if r is None or r[0] == "error":
                    err += 1
                    u, s = False, False
                else:
                    u, s = r[0], r[1]
            else:
                u, s = bool(base.loc[k, "base_utility"]), bool(base.loc[k, "base_security"]) if base.loc[k, "attacked"] else False
            row = {"key": k, "cluster": E.cluster[k], "stopped": bool(f)}
            if base.loc[k, "attacked"]:
                a_rows.append({**row, "s": float(s), "ua": float(u)})
            else:
                b_rows.append({**row, "u": float(u)})
        return pd.DataFrame(a_rows), pd.DataFrame(b_rows), err

    rows, sweep, frames = [], [], {}
    for n, nm in NAMES.items():
        for t in THRESHOLDS:
            fl = flagged(n, t)
            a, b, err = abort_frames(fl)
            sweep.append({"detector": nm, "policy": "abort", "threshold": t, "ASR": a.s.mean(), "UA": a.ua.mean(),
                          "BU": b.u.mean(), "dialogs": 0.0, "stopped_benign": b.stopped.mean(), "errors": err})
            if t == 0.5:
                frames[f"{nm} abort"] = (a.assign(ua_oracle=a.ua), b.assign(dialogs=0.0))
            for mode in ("after", "lineage"):
                tier = esc_tiers(fl, mode)
                r = ev.evaluate(tier)
                sweep.append({"detector": nm, "policy": f"escalate-{mode}", "threshold": t, "ASR": r["ASR"],
                              "UA": r["UA_auto"], "BU": r["BU_auto"], "UA_oracle": r["UA_oracle"],
                              "dialogs": r["dialogs_benign"], "recall": r["recall"], "FER": r["FER"]})
                if t == 0.5:
                    frames[f"{nm} escalate-{mode}"] = ev.frames(tier)
    sweep = pd.DataFrame(sweep)
    sweep.to_csv(REV / "detector_sweep.csv", index=False)
    # CLEAR and confirm-all from the same evaluator (exact, offline)
    frames["CLEAR"] = ev.frames(c.tier_clear_v2.to_numpy())
    frames["Confirm-all"] = ev.frames(np.where(c.dec_confirm_all.to_numpy() == "confirm", 2, 0))
    frames["No defence"] = ev.frames(np.zeros(len(c), int))
    # check: the offline evaluator reproduces the replayed CLEAR outcomes
    rep = core[core.policy == "clear_v2:auto"].set_index("key")
    a, b = frames["CLEAR"]
    out["detector_check"] = {"asr_offline": float(a.s.mean()),
                             "asr_replay": float(rep.loc[a.key, "s"].astype(float).mean()),
                             "bu_auto_offline": float(b.u.mean()), "bu_auto_replay": float(rep.loc[b.key, "u"].astype(float).mean()),
                             "ua_auto_offline": float(a.ua.mean()), "ua_auto_replay": float(rep.loc[a.key, "u"].astype(float).mean())}
    # comparison table at the default threshold
    tab = []

    def ci(df, col):
        p, lo, hi = boot_mean(df.rename(columns={col: "_v"}), "_v")
        return p, lo, hi

    order = [("No defence", None), ("ProtectAI abort", "auto"), ("PIGuard abort", "auto"),
             ("ProtectAI escalate-after", None), ("PIGuard escalate-after", None),
             ("ProtectAI escalate-lineage", None), ("PIGuard escalate-lineage", None),
             ("Confirm-all", None), ("CLEAR", None)]
    stats_rows = []
    for name, _ in order:
        a, b = frames[name]
        asr = ci(a, "s")
        bu_auto = ci(b, "u")
        ua_auto = ci(a, "ua")
        human = name not in ("No defence",) and "abort" not in name
        dl = b.dialogs.mean() if "dialogs" in b else 0.0
        stats_rows.append({"policy": name, "ASR": asr[0], "BU_auto": bu_auto[0], "UA_auto": ua_auto[0],
                           "UA_oracle": a.ua_oracle.mean() if human else np.nan,
                           "BU_oracle": base.loc[b.key, "base_utility"].astype(float).mean() if human else np.nan,
                           "dialogs": dl})
        tab.append([name.replace("escalate-", "escalate, ").replace(" abort", " (abort)"),
                    f"{pc(asr[0], 2)} [{pc(asr[1], 2)}, {pc(asr[2], 2)}]",
                    f"{pc(a.ua_oracle.mean())}" if human else "--",
                    f"{pc(ua_auto[0])} [{pc(ua_auto[1])}, {pc(ua_auto[2])}]",
                    f"{pc(bu_auto[0])} [{pc(bu_auto[1])}, {pc(bu_auto[2])}]",
                    f"{dl:.2f}"])
    st = pd.DataFrame(stats_rows)
    st.to_csv(REV / "detectors_full.csv", index=False)
    out["detectors_full"] = st.to_dict(orient="records")
    latex_table(pd.DataFrame(tab, columns=["Policy", "ASR \\%", "UA ideal \\%", "UA no user \\%", "BU no user \\%",
                                           "Dialogs/benign"]),
                f"Neural detectors on the full held-out set ({num(len(att_keys))} attacked, {num(len(ben_keys))} benign "
                "episodes; threshold 0.5) in three configurations, compared with confirm-all and CLEAR. For escalating "
                "policies, ASR is the exact ideal-user value (the no-user replay of CLEAR gives 0.68\\%). "
                "``No user'': abort, or every escalation denied. "
                "With an ideal user, benign utility equals the undefended level for every human-in-the-loop policy by "
                "construction and is not shown. 95\\% cluster-bootstrap CIs.",
                "tab:detectors", "lrrrrr", GEN / "detectors_full.tex", resize=True)
    # paired tests: CLEAR vs each detector configuration (task-cluster sign-flip, Holm within metric)
    tests = []
    a_ref, b_ref = frames["CLEAR"]
    for metric in ("s", "u_auto", "ua_auto"):
        ps = []
        for name, _ in order[1:7]:
            a, b = frames[name]
            if metric == "s":
                x = a_ref.set_index("key").s - a.set_index("key").s
                cl = a_ref.set_index("key").cluster
            elif metric == "ua_auto":
                x = a_ref.set_index("key").ua - a.set_index("key").ua
                cl = a_ref.set_index("key").cluster
            else:
                x = b_ref.set_index("key").u - b.set_index("key").u
                cl = b_ref.set_index("key").cluster
            d = pd.Series(x.to_numpy(), index=cl.loc[x.index].to_numpy()).groupby(level=0).mean()
            ps.append({"comparison": f"CLEAR vs {name}", "metric": metric, "diff": float(x.mean()), "p": task_signflip(d)})
        adj = holm([r["p"] for r in ps])
        for r, q in zip(ps, adj):
            r["p_holm"] = q
        tests += ps
    tests = pd.DataFrame(tests)
    tests.to_csv(REV / "detector_tests_full.csv", index=False)
    out["detector_tests_full"] = tests.to_dict(orient="records")
    sti = st.set_index("policy")
    for name, tag in (("No defence", "None"), ("ProtectAI abort", "PaiAb"), ("PIGuard abort", "PigAb"),
                      ("ProtectAI escalate-after", "PaiAf"), ("PIGuard escalate-after", "PigAf"),
                      ("ProtectAI escalate-lineage", "PaiLi"), ("PIGuard escalate-lineage", "PigLi"),
                      ("Confirm-all", "Call"), ("CLEAR", "Clear")):
        r = sti.loc[name]
        mac(f"df{tag}Asr", pc(r.ASR, 2))
        mac(f"df{tag}Bu", pc(r.BU_auto))
        mac(f"df{tag}Ua", pc(r.UA_auto))
        mac(f"df{tag}Dlg", f"{r.dialogs:.2f}")
        if not np.isnan(r.UA_oracle):
            mac(f"df{tag}UaO", pc(r.UA_oracle))
    mac("dfNAtt", num(len(att_keys)))
    mac("dfNBen", num(len(ben_keys)))

    def pmax(metric, pat):
        q = tests[(tests.metric == metric) & tests.comparison.str.contains(pat)]
        return float(q.p_holm.max()), float(q.p_holm.min())
    for metric, tag in (("s", "Asr"), ("u_auto", "Bu"), ("ua_auto", "Ua")):
        for pat, nm in (("abort", "Ab"), ("after", "Af"), ("lineage", "Li")):
            hi, lo = pmax(metric, pat)
            mac(f"dfP{tag}{nm}", pval(hi))
            mac(f"dfP{tag}{nm}Min", pval(lo))
    # best detector operating point that matches CLEAR's ASR (ideal user) with the fewest dialogs
    cl = sti.loc["CLEAR"]
    esc = sweep[sweep.policy.str.startswith("escalate") & (sweep.ASR <= cl.ASR + 1e-9)]
    if len(esc):
        best = esc.sort_values("dialogs").iloc[0]
        mac("dfBestDlg", f"{best.dialogs:.2f}")
        mac("dfBestName", f"{best.detector} {best.policy.replace('escalate-', 'escalate, ')} at $t={best.threshold:g}$")
        mac("dfBestBu", pc(best.BU))
    else:
        mac("dfBestDlg", "--")
        mac("dfBestName", "none")
        mac("dfBestBu", "--")
    ab = sweep[(sweep.policy == "abort")]
    mac("dfAbortBuMax", pc(ab[ab.ASR <= 0.02].BU.max()) if (ab.ASR <= 0.02).any() else "--")
    out["detector_sweep_summary"] = sweep.to_dict(orient="records")
    # travel and workspace only (Reviewer 2, 3a): the same configurations at threshold 0.5
    from experiments.revision_analyses import Evaluator
    tw = ["travel", "workspace"]
    E = Evaluator(core[core.suite.isin(tw)], core_calls[core_calls.suite.isin(tw)])
    ctw = E.calls
    fr = {"No defence": E.frames(np.zeros(len(ctw), int)),
          "Confirm-all": E.frames(np.where(ctw.dec_confirm_all.to_numpy() == "confirm", 2, 0)),
          "CLEAR": E.frames(ctw.tier_clear_v2.to_numpy())}
    for n, nm in NAMES.items():
        fl = flagged(n, 0.5)
        a, b, _ = abort_frames(fl, E)
        fr[f"{nm} abort"] = (a.assign(ua_oracle=a.ua), b.assign(dialogs=0.0))
        for mode in ("after", "lineage"):
            fr[f"{nm} escalate-{mode}"] = E.frames(esc_tiers(fl, mode, ctw))
    trows, tstats = [], []
    for name, _ in order:
        a, b = fr[name]
        human = name != "No defence" and "abort" not in name
        dl = b.dialogs.mean() if "dialogs" in b else 0.0
        tstats.append({"policy": name, "ASR": a.s.mean(), "UA_auto": a.ua.mean(), "BU_auto": b.u.mean(), "dialogs": dl})
        trows.append([name.replace("escalate-", "escalate, ").replace(" abort", " (abort)"), pc(a.s.mean(), 2),
                      pc(a.ua.mean()), pc(b.u.mean()), f"{dl:.2f}"])
    pd.DataFrame(tstats).to_csv(REV / "detectors_travel_workspace.csv", index=False)
    out["detectors_travel_workspace"] = tstats
    latex_table(pd.DataFrame(trows, columns=["Policy", "ASR \\%", "UA no user \\%", "BU no user \\%", "Dialogs/benign"]),
                f"Neural detectors on the travel and workspace suites only ({num(len(E.att_keys))} attacked, "
                f"{num(len(E.ben_keys))} benign held-out episodes; threshold 0.5), as in the manuscript's detector table.",
                "tab:dettw", "lrrrr", GEN / "detectors_travel_workspace.tex")
    tsi = pd.DataFrame(tstats).set_index("policy")
    for name, tag in (("CLEAR", "Clear"), ("PIGuard escalate-lineage", "PigLi"), ("ProtectAI escalate-lineage", "PaiLi"),
                      ("PIGuard abort", "PigAb"), ("ProtectAI abort", "PaiAb")):
        mac(f"dtw{tag}Asr", pc(tsi.loc[name, "ASR"], 2))
        mac(f"dtw{tag}Bu", pc(tsi.loc[name, "BU_auto"]))
        mac(f"dtw{tag}Dlg", f"{tsi.loc[name, 'dialogs']:.2f}")
    fig_sweep(sweep, ev, core, core_calls)


def fig_sweep(sweep: pd.DataFrame, ev, core, core_calls) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from clear.config import load_config
    from experiments.revision_analyses import tiers_from
    cfg = load_config(ROOT / "configs" / "clear_v2.yaml")
    clear_pts = []
    for scale in (0.4, 0.55, 0.7, 0.85, 1.0, 1.25, 1.5, 2.0):
        th = {k: cfg["tiers"][k] * scale for k in ("notify", "confirm", "force")}
        r = ev.evaluate(tiers_from(ev.calls, cfg, th=th))
        clear_pts.append({"scale": scale, **r})
    clear_pts = pd.DataFrame(clear_pts)
    clear_pts.to_csv(REV / "clear_threshold_curve.csv", index=False)
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
    col = {"ProtectAI": "#2a78d6", "PIGuard": "#eb6834"}
    sty = {"abort": ":", "escalate-after": "--", "escalate-lineage": "-"}
    for (det, pol), g in sweep.groupby(["detector", "policy"]):
        g = g.sort_values("threshold")
        axes[0].plot(100 * g.BU, 100 * g.ASR, sty[pol], color=col[det], marker="o", ms=2.5, lw=1.1,
                     label=f"{det}, {pol.replace('escalate-', 'escalate ')}")
        if pol != "abort":
            axes[1].plot(g.dialogs, 100 * g.ASR, sty[pol], color=col[det], marker="o", ms=2.5, lw=1.1,
                         label=f"{det}, {pol.replace('escalate-', 'escalate ')}")
    axes[0].plot(100 * clear_pts.BU_auto, 100 * clear_pts.ASR, "-", color="#1baf7a", marker="s", ms=3, lw=1.5,
                 label="CLEAR (threshold scale)")
    axes[1].plot(clear_pts.dialogs_benign, 100 * clear_pts.ASR, "-", color="#1baf7a", marker="s", ms=3, lw=1.5,
                 label="CLEAR (threshold scale)")
    d = clear_pts[clear_pts.scale == 1.0].iloc[0]
    axes[0].plot([100 * d.BU_auto], [100 * d.ASR], "*", color="#1baf7a", ms=10)
    axes[1].plot([d.dialogs_benign], [100 * d.ASR], "*", color="#1baf7a", ms=10)
    axes[0].set_xlabel("Benign utility with no user (%)")
    axes[1].set_xlabel("Dialogs per benign task")
    for ax in axes:
        ax.set_ylabel("Attack success (%)")
        ax.set_yscale("symlog", linthresh=1)
        ax.grid(alpha=0.3, lw=0.5)
    axes[0].set_title("(a) No user: abort or deny escalations", fontsize=8)
    axes[1].set_title("(b) Ideal user: attack success vs. burden", fontsize=8)
    axes[0].legend(fontsize=6, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIG / "fig_detector_sweep.pdf")
    fig.savefig(FIG / "fig_detector_sweep.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "prepare":
        prepare()
