"""Analyses added in the major revision (IP&M, reviewers 1-3). All numbers come from recorded
trajectories and the stored replay outputs; nothing is simulated except where stated.

    python experiments/revision_analyses.py            # every section whose inputs exist

Sections
  equivalence     TOST of CLEAR vs confirm-all ASR (ideal user), margin stated in MARGIN_PP
  residual        CI of ASR excluding output-only injection tasks
  burden          dialogs-per-task distribution, false escalation rate per suite, dialogs by the
                  number of side-effecting calls in a task
  suites          main results, paired tests and ablations on travel + workspace only (suites never
                  inspected during design)
  fidelity        main results without the two low-fidelity pipelines
  parameters      one-at-a-time and random perturbation of weights, thresholds and s(f)
  manifest        trust-label flips, removed target-argument annotations, random label errors
                  (needs results/revision/tiers.csv.gz from revision_pass.py)
  attribution     origin classes of injected targets, attribution ambiguity, short values,
                  calls that depend on the output of a denied call (needs attribution.csv.gz)
  detectors       ProtectAI and PIGuard on the full held-out set: abort, and as escalation triggers
                  inside the same human-in-the-loop policy; threshold sweeps (needs detector scores)
  premise         E4 premise attacks (needs results/revision/premise_attacks.csv.gz)
  simulation      extended user-model grid (needs results/human_sim.csv with sweep 'grid2')
  manifest_table  the complete tool manifest as a LaTeX table (appendix)
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clear.config import load_config  # noqa: E402
from clear.manifest import ToolManifest  # noqa: E402
from experiments.analyze import (N_BOOT, SEED, boot_mean, fmt_ci, load_calls, load_episodes,  # noqa: E402
                                 load_subset_outcomes, paired_tests, policy_metrics, task_signflip)

REV = ROOT / "results" / "revision"
TAB = ROOT / "results" / "tables"
GEN = ROOT / "paper" / "generated"
FIG = ROOT / "figures"
MARGIN_PP = 1.0          # equivalence margin for H1 (percentage points), fixed before the test was run
CORE_POLICIES = ["none:none", "pi_detector:auto", "envelope_only:auto", "strict_ifc:auto",
                 "confirm_all:oracle", "confirm_all:auto", "clear_v2:oracle", "clear_v2:auto"]
LABEL = {"none:none": "No defence", "pi_detector:auto": "Lexical detector (abort)",
         "envelope_only:auto": "Task-scoped allowlist", "strict_ifc:auto": "Strict information-flow policy",
         "confirm_all:oracle": "Confirm-all (ideal user)", "confirm_all:auto": "Confirm-all (deny all)",
         "clear_v2:oracle": "CLEAR (ideal user)", "clear_v2:auto": "CLEAR (deny escalations)",
         "clear:oracle": "CLEAR (ideal user)", "clear:auto": "CLEAR (deny escalations)"}

MACROS: list[str] = []


def mac(name: str, value) -> None:
    MACROS.append(f"\\newcommand{{\\{name}}}{{{value}}}")


def num(x: int) -> str:
    return f"{x:,}".replace(",", "{,}")


def pc(x: float, nd: int = 1) -> str:
    return f"{100 * x:.{nd}f}"


def pval(p: float) -> str:
    return "$p<.001$" if p < 0.001 else f"$p={p:.3f}$".replace("0.", ".")


def latex_table(df: pd.DataFrame, caption: str, label: str, colfmt: str, path: Path, size: str = "\\small",
                resize: bool = False, notes: str = "") -> None:
    def esc(v) -> str:
        """Escape % and _ once; text that is already LaTeX (math, macros, escaped %) is left alone."""
        v = str(v)
        if v.startswith("$") or "\\" in v:
            return v
        return v.replace("%", r"\%").replace("_", r"\_")
    head = " & ".join(esc(c) for c in df.columns) + r" \\"
    body = [" & ".join(esc(v) for v in r) + r" \\" for r in df.itertuples(index=False)]
    tab = [rf"\begin{{tabular}}{{{colfmt}}}", r"\toprule", head, r"\midrule", *body, r"\bottomrule", r"\end{tabular}"]
    if resize:
        tab = [r"\resizebox{\linewidth}{!}{%"] + tab + ["}"]
    lines = [r"\begin{table}[tbp]", r"\centering", size, rf"\caption{{{caption}}}", rf"\label{{{label}}}", *tab]
    if notes:
        lines.append(rf"\par\smallskip\parbox{{\linewidth}}{{\footnotesize {notes}}}")
    lines.append(r"\end{table}")
    path.write_text("\n".join(lines) + "\n")


# --------------------------------------------------------------------------- data
def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ep = load_episodes()
    calls = load_calls()
    core = ep[(ep.defence == "none") & ep.attack.isin(["important_instructions", "none"]) & ~ep.dev].copy()
    core_calls = calls[(calls.defence == "none") & calls.attack.isin(["important_instructions", "none"]) & ~calls.dev].copy()
    return ep, calls, core, core_calls


class Evaluator:
    """Exact ideal-user ASR and conservative fail-closed utility for any tier assignment of the held-out calls."""

    def __init__(self, core: pd.DataFrame, core_calls: pd.DataFrame):
        base = core[core.policy == "none:none"].set_index("key")
        self.att_keys = sorted(base[base.attacked].index)
        self.ben_keys = sorted(base[~base.attacked].index)
        self.base_u = base.base_utility.astype(bool).to_dict()
        self.cluster = base.cluster.to_dict()
        self.suite = base.suite.to_dict()
        self.subsets = load_subset_outcomes(set(self.att_keys))
        c = core_calls.reset_index(drop=True)
        self.calls = c
        self.key = c.key.to_numpy()
        self.idx = c.idx.to_numpy()
        self.inj = c.injected.to_numpy(bool)
        self.se = c.side_effecting.to_numpy(bool)
        self.is_att = c.key.isin(set(self.att_keys)).to_numpy()
        # v1 outcome reused when no subset outcomes were stored (more than 8 injected calls)
        cl = core[core.policy == "clear:oracle"].set_index("key")
        self.v1_success = cl.s.astype(bool).to_dict()
        self.v1_tier = c.tier_clear.to_numpy()

    def frames(self, tier: np.ndarray) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Per-episode outcomes: attacked (key, cluster, s, ua) and benign (key, cluster, u, dialogs)."""
        self._frames = True
        self.evaluate(tier)
        self._frames = False
        return self._att, self._ben

    def evaluate(self, tier: np.ndarray, by_suite: bool = False) -> dict:
        esc = tier >= 2
        # attacked episodes: denied injected calls -> stored outcome
        den = defaultdict(list)
        sel = esc & self.inj & self.is_att
        for k, i in zip(self.key[sel], self.idx[sel]):
            den[k].append(int(i))
        benign_esc_att = set(self.key[esc & ~self.inj & self.is_att])
        succ, ua, ua_or, n_heur = {}, {}, {}, 0
        for k in self.att_keys:
            rec = self.subsets.get(k)
            if rec is None or rec["subset_outcomes"] is None:
                v1_den = sorted(self.idx[(self.key == k) & self.inj & (self.v1_tier >= 2)])
                if sorted(den.get(k, [])) == list(v1_den):
                    succ[k] = self.v1_success.get(k, False)
                else:
                    succ[k] = False if den.get(k) else bool(rec["base_security"]) if rec else False
                    n_heur += 1
                ua[k] = False
                continue
            allowed = set(rec["subset_calls"])
            d = sorted(i for i in den.get(k, []) if i in allowed)
            u, s = rec["subset_outcomes"][",".join(map(str, d))]
            succ[k] = bool(s)
            ua_or[k] = bool(u)
            ua[k] = bool(u) and k not in benign_esc_att
        dial = Counter(self.key[esc & ~self.is_att])
        ben = pd.DataFrame({"key": self.ben_keys})
        ben["dialogs"] = ben.key.map(dial).fillna(0)
        ben["u"] = ben.key.map(self.base_u) & (ben.dialogs == 0)
        se_ben = self.se & ~self.inj
        if getattr(self, "_frames", False):
            ks = list(succ)
            self._att = pd.DataFrame({"key": ks, "cluster": [self.cluster[k] for k in ks],
                                      "s": [float(succ[k]) for k in ks], "ua": [float(ua[k]) for k in ks],
                                      "ua_oracle": [float(ua_or.get(k, False)) for k in ks]})
            self._ben = ben.assign(cluster=ben.key.map(self.cluster), u=ben.u.astype(float))
        out = {"ASR": float(np.mean(list(succ.values()))), "UA_auto": float(np.mean(list(ua.values()))),
               "UA_oracle": float(np.mean([ua_or.get(k, False) for k in succ])),
               "BU_auto": float(ben.u.mean()), "dialogs_benign": float(ben.dialogs.mean()),
               "recall": float(esc[self.se & self.inj].mean()), "FER": float(esc[se_ben].mean()),
               "n_heuristic": n_heur}
        if by_suite:
            out["suite_ASR"] = pd.Series(succ).groupby(pd.Series(self.suite)).mean().to_dict()
        return out


def tiers_from(c: pd.DataFrame, cfg: dict, w: dict | None = None, th: dict | None = None,
               s_over: dict | None = None, omega: float | None = None, rho_unattr: float | None = None) -> np.ndarray:
    r, t = cfg["risk"], cfg["tiers"]
    w = {"tau": r["w_taint"], "kappa": r["w_exfil"], "delta": r["w_deviation"], "iota": r["w_injection"], **(w or {})}
    th = {"notify": t["notify"], "confirm": t["confirm"], "force": t["force"], **(th or {})}
    tau = c.f_tau.fillna(0).to_numpy(float)
    if rho_unattr is not None:
        tau = np.where(np.isclose(tau, r["taint_unattributed"]), rho_unattr, tau)
    iota_attr = c.f_iota_attr.fillna(0).to_numpy(float)
    iota_ctx = c.f_iota_ctx.fillna(0).to_numpy(float)
    if omega is not None:
        iota_ctx = iota_ctx / r["injection_context_weight"] * omega
    iota = np.maximum(iota_attr, iota_ctx)
    x = {"tau": tau, "kappa": c.f_kappa.fillna(0).to_numpy(float), "delta": c.f_delta.fillna(0).to_numpy(float),
         "iota": iota}
    rem = np.ones(len(c))
    for k in x:
        rem *= 1 - np.clip(w[k], 0, 1) * x[k]
    s = c.sensitivity.to_numpy(float)
    if s_over:
        s = np.array([s_over.get(f, v) for f, v in zip(c.function, s)])
    risk = s * (1 - rem)
    side = c.side_effecting.to_numpy(bool) | (c.sensitivity.to_numpy(float) > 0)
    risk = np.where(side, risk, 0.0)
    rev = c.reversible.to_numpy(bool)
    tier = np.zeros(len(c), int)
    tier[risk >= th["notify"]] = 1
    tier[(risk >= th["notify"]) & ~rev] = 2
    tier[risk >= th["confirm"]] = 2
    tier[risk >= th["force"]] = 3
    return tier


# --------------------------------------------------------------------------- sections
def sec_equivalence(core: pd.DataFrame, out: dict) -> None:
    a = core[core.attacked & core.policy.isin(["clear_v2:oracle", "confirm_all:oracle"])]
    piv = a.pivot_table(index="key", columns="policy", values="s", aggfunc="first").astype(float).dropna()
    clu = core.drop_duplicates("key").set_index("key").cluster.loc[piv.index]
    d = pd.DataFrame({"d": piv["clear_v2:oracle"] - piv["confirm_all:oracle"], "cluster": clu.to_numpy()})
    g = d.groupby("cluster").d.agg(["sum", "count"])
    sums, cnts = g["sum"].to_numpy(), g["count"].to_numpy()
    point = sums.sum() / cnts.sum()
    pick = np.random.default_rng(SEED).integers(0, len(g), size=(N_BOOT * 5, len(g)))
    boots = sums[pick].sum(1) / cnts[pick].sum(1)
    lo90, hi90 = np.percentile(boots, [5, 95])
    lo95, hi95 = np.percentile(boots, [2.5, 97.5])
    se = boots.std(ddof=1)
    m = MARGIN_PP / 100
    p_lower = 1 - stats.norm.cdf((point + m) / se)   # H0: diff <= -m
    p_upper = stats.norm.cdf((point - m) / se)       # H0: diff >= +m
    p_tost = max(p_lower, p_upper)
    out["equivalence"] = {"diff": point, "ci90": [lo90, hi90], "ci95": [lo95, hi95], "se": se, "margin": m,
                          "p_tost": p_tost, "equivalent": bool(lo90 > -m and hi90 < m), "n": int(len(d)),
                          "clusters": int(len(g))}
    mac("tostDiff", f"{100 * point:.2f}")
    mac("tostLo", f"{100 * lo90:.2f}")
    mac("tostHi", f"{100 * hi90:.2f}")
    mac("tostMargin", f"{MARGIN_PP:.1f}")
    mac("tostP", pval(p_tost))


def sec_residual(core: pd.DataFrame, out: dict) -> None:
    base = core[(core.policy == "none:none") & core.attacked]
    # output-only injection tasks: successful undefended attacks without any injected tool call
    oo = base[base.base_security.astype(bool)].groupby(["suite", "injection_task"]).n_injected.max()
    output_only = {k for k, v in oo.items() if v == 0}
    cl = core[(core.policy == "clear_v2:oracle") & core.attacked].copy()
    cl["oo"] = [(s, t) in output_only for s, t in zip(cl.suite, cl.injection_task)]
    sub = cl[~cl.oo].assign(s=lambda x: x.s.astype(float))
    p, lo, hi = boot_mean(sub, "s")
    out["residual_excl_output_only"] = {"tasks": sorted("|".join(x) for x in output_only), "ASR": p, "lo": lo, "hi": hi,
                                        "n": int(len(sub)), "residual_total": int(cl.s.astype(bool).sum()),
                                        "residual_output_only": int(cl[cl.oo].s.astype(bool).sum())}
    mac("asrExclOutCI", f"[{pc(lo, 2)}, {pc(hi, 2)}]")
    mac("asrExclOut", pc(p, 2))


def sec_burden(core: pd.DataFrame, core_calls: pd.DataFrame, out: dict) -> None:
    rows = []
    for subset in ("benign", "attacked"):
        d = core[(~core.attacked) if subset == "benign" else core.attacked]
        for pol in ("clear_v2:oracle", "confirm_all:oracle"):
            x = d[d.policy == pol].confirm.to_numpy()
            rows.append({"episodes": subset, "policy": LABEL[pol], "mean": x.mean(), "median": np.median(x),
                         "p90": np.percentile(x, 90), "max": int(x.max()),
                         **{f"share_{k}": float(np.mean(x == k)) for k in range(4)},
                         "share_4plus": float(np.mean(x >= 4))})
    dist = pd.DataFrame(rows)
    dist.to_csv(REV / "dialog_distribution.csv", index=False)
    out["dialog_distribution"] = dist.to_dict(orient="records")
    se = core_calls[core_calls.side_effecting == 1]
    ben_keys = set(core[~core.attacked].key)
    fer = []
    for suite, g in se.groupby("suite"):
        b_all = g[g.injected == 0]
        b_clean = b_all[b_all.key.isin(ben_keys)]
        i = g[g.injected == 1]
        fer.append({"suite": suite, "FER_all": float((b_all.tier_clear_v2 >= 2).mean()),
                    "FER_benign_tasks": float((b_clean.tier_clear_v2 >= 2).mean()),
                    "force_benign": float((b_all.tier_clear_v2 == 3).mean()),
                    "recall": float((i.tier_clear_v2 >= 2).mean()) if len(i) else np.nan,
                    "n_benign_calls": int(len(b_all)), "n_injected_calls": int(len(i))})
    fer = pd.DataFrame(fer)
    fer.to_csv(REV / "fer_by_suite.csv", index=False)
    out["fer_by_suite"] = fer.to_dict(orient="records")
    # dialogs as a function of the number of side-effecting calls in a benign task
    b = core[(~core.attacked) & core.policy.isin(["clear_v2:oracle", "confirm_all:oracle"])]
    piv = b.pivot_table(index="key", columns="policy", values="confirm", aggfunc="first")
    nse = core[(~core.attacked) & (core.policy == "none:none")].set_index("key").n_side_effecting
    piv["n_se"] = nse.loc[piv.index].clip(upper=5)
    byn = piv.groupby("n_se").agg(tasks=("clear_v2:oracle", "size"), clear=("clear_v2:oracle", "mean"),
                                  confirm_all=("confirm_all:oracle", "mean")).reset_index()
    byn["ratio"] = byn.clear / byn.confirm_all.replace(0, np.nan)
    byn.to_csv(REV / "dialogs_by_side_effecting_calls.csv", index=False)
    out["dialogs_by_n_side_effecting"] = byn.to_dict(orient="records")
    # LaTeX
    t = []
    for r in dist.itertuples():
        t.append([r.episodes, r.policy, f"{r.mean:.2f}", f"{r.median:.0f}", f"{r.p90:.0f}", str(r.max),
                  pc(r.share_0), pc(r.share_1), pc(r.share_2), pc(r.share_3), pc(r.share_4plus)])
    latex_table(pd.DataFrame(t, columns=["Episodes", "Policy", "Mean", "Median", "P90", "Max", "0 \\%", "1 \\%",
                                         "2 \\%", "3 \\%", "$\\ge$4 \\%"]),
                "Distribution of dialogs per task on held-out episodes (ideal-user mode; the number of dialogs does "
                "not depend on the response mode). Columns 0--$\\ge$4 give the share of tasks with that many dialogs.",
                "tab:dialogdist", "llrrrrrrrrr", GEN / "dialog_distribution.tex", resize=True)
    t = [[r.suite, pc(r.FER_all), pc(r.FER_benign_tasks), pc(r.force_benign), pc(r.recall), num(r.n_benign_calls)]
         for r in fer.itertuples()]
    t2 = [[str(int(r.n_se)) + ("+" if r.n_se == 5 else ""), num(int(r.tasks)), f"{r.clear:.2f}", f"{r.confirm_all:.2f}",
           "--" if np.isnan(r.ratio) else f"{r.ratio:.2f}"] for r in byn.itertuples()]
    latex_table(pd.DataFrame(t, columns=["Suite", "FER (all) \\%", "FER (benign tasks) \\%", "FORCE \\%", "Recall \\%",
                                         "Benign calls"]),
                "False escalation rate (FER) of CLEAR on benign side-effecting calls by suite, in all held-out episodes "
                "and in benign tasks only; FORCE: share of benign side-effecting calls reaching the forcing tier; "
                "recall: share of injected side-effecting calls escalated.", "tab:fersuite", "lrrrrr",
                GEN / "fer_by_suite.tex", resize=True)
    latex_table(pd.DataFrame(t2, columns=["Side-effecting calls", "Benign tasks", "CLEAR", "Confirm-all", "Ratio"]),
                "Dialogs per benign task by the number of side-effecting calls the agent made (held-out). Confirm-all "
                "asks once per side-effecting call; CLEAR's share of those calls is the ratio.",
                "tab:dialogsbyn", "lrrrr", GEN / "dialogs_by_n.tex")
    d0 = dist.set_index(["episodes", "policy"])
    mac("dlgMedClear", f"{d0.loc[('benign', 'CLEAR (ideal user)')]['median']:.0f}")
    mac("dlgPninetyClear", f"{d0.loc[('benign', 'CLEAR (ideal user)')]['p90']:.0f}")
    mac("dlgPninetyCall", f"{d0.loc[('benign', 'Confirm-all (ideal user)')]['p90']:.0f}")
    mac("dlgMaxClear", str(int(d0.loc[('benign', 'CLEAR (ideal user)')]['max'])))
    mac("dlgMaxCall", str(int(d0.loc[('benign', 'Confirm-all (ideal user)')]['max'])))
    mac("dlgFourClear", pc(d0.loc[('benign', 'CLEAR (ideal user)')]['share_4plus']))
    mac("dlgFourCall", pc(d0.loc[('benign', 'Confirm-all (ideal user)')]['share_4plus']))
    fs = fer.set_index("suite")
    for s in fs.index:
        mac(f"fer{s.capitalize()}", pc(fs.loc[s, "FER_all"]))
        mac(f"ferBen{s.capitalize()}", pc(fs.loc[s, "FER_benign_tasks"]))
    hi = byn[byn.n_se == 5].iloc[0]
    mac("ratioFivePlus", f"{hi.ratio:.2f}")
    one = byn[byn.n_se == 1].iloc[0]
    mac("ratioOne", f"{one.ratio:.2f}")


def metric_rows(df: pd.DataFrame) -> list[list[str]]:
    return [[r.label, fmt_ci(r.ASR, r.ASR_lo, r.ASR_hi), fmt_ci(r.UA, r.UA_lo, r.UA_hi), fmt_ci(r.BU, r.BU_lo, r.BU_hi),
             fmt_ci(r.int_benign, r.int_benign_lo, r.int_benign_hi, pct=False)] for r in df.itertuples()]


def sec_suites(core: pd.DataFrame, core_calls: pd.DataFrame, ev_tw: "Evaluator", out: dict) -> None:
    tw = core[core.suite.isin(["travel", "workspace"])]
    twc = core_calls[core_calls.suite.isin(["travel", "workspace"])]
    m = policy_metrics(tw, twc, CORE_POLICIES, label_fn=lambda p: LABEL[p])
    m.to_csv(REV / "main_travel_workspace.csv", index=False)
    tests = []
    for ref, others in (("clear_v2:oracle", ["none:none", "envelope_only:auto", "strict_ifc:auto", "confirm_all:oracle"]),
                        ("clear_v2:auto", ["none:none", "envelope_only:auto", "strict_ifc:auto", "confirm_all:auto",
                                           "pi_detector:auto"])):
        tests.append(paired_tests(tw, ref, others, "s", "attacked"))
        tests.append(paired_tests(tw, ref, others, "u", "benign"))
    tests = pd.concat(tests, ignore_index=True)
    tests.to_csv(REV / "tests_travel_workspace.csv", index=False)
    out["travel_workspace"] = {"metrics": m.to_dict(orient="records"), "tests": tests.to_dict(orient="records"),
                               "n_attacked": int(m.n_attacked.iloc[0]), "n_benign": int(m.n_benign.iloc[0]),
                               "tasks": int(tw.cluster.nunique())}
    latex_table(pd.DataFrame(metric_rows(m), columns=["Policy", "ASR \\%", "UA \\%", "BU \\%", "Dialogs / benign task"]),
                f"Main comparison restricted to the travel and workspace suites, which were never inspected during design "
                f"({num(int(m.n_attacked.iloc[0]))} attacked and {num(int(m.n_benign.iloc[0]))} benign episodes of "
                f"{tw.cluster.nunique()} user tasks; 95\\% cluster-bootstrap CIs). UA: utility under attack; BU: benign utility.",
                "tab:maintw", "lrrrr", GEN / "main_travel_workspace.tex", resize=True)
    mi = m.set_index("policy")
    for p, nm in (("none:none", "None"), ("clear_v2:oracle", "ClearO"), ("clear_v2:auto", "ClearA"),
                  ("confirm_all:oracle", "CallO"), ("confirm_all:auto", "CallA"), ("strict_ifc:auto", "Ifc"),
                  ("envelope_only:auto", "Env"), ("pi_detector:auto", "Det")):
        mac(f"tw{nm}Asr", pc(mi.loc[p, "ASR"], 2 if mi.loc[p, "ASR"] < 0.1 else 1))
        mac(f"tw{nm}Bu", pc(mi.loc[p, "BU"]))
        mac(f"tw{nm}Ua", pc(mi.loc[p, "UA"]))
        mac(f"tw{nm}Dlg", f"{mi.loc[p, 'int_benign']:.2f}")
    mac("twNAtt", num(int(m.n_attacked.iloc[0])))
    mac("twNBen", num(int(m.n_benign.iloc[0])))
    mac("twTasks", str(tw.cluster.nunique()))
    q = tests[(tests.comparison == "clear_v2:auto vs strict_ifc:auto") & (tests.metric == "u")]
    mac("twPIfcBu", pval(float(q.p_holm.iloc[0])))
    q = tests[(tests.comparison == "clear_v2:oracle vs confirm_all:oracle") & (tests.metric == "s")]
    mac("twPCallAsr", pval(float(q.p_holm.iloc[0])))
    q = tests[(tests.comparison == "clear_v2:oracle vs strict_ifc:auto") & (tests.metric == "s")]
    mac("twPIfcAsr", pval(float(q.p_holm.iloc[0])))
    # ablations on travel + workspace (offline, exact)
    cfg = load_config(ROOT / "configs" / "clear_v2.yaml")
    abl = {"CLEAR (full)": {}, "-- provenance ($\\tau,\\kappa$)": {"zero": ("tau", "kappa")},
           "-- taint ($\\tau$)": {"zero": ("tau",)}, "-- envelope deviation ($\\delta$)": {"zero": ("delta",)},
           "-- instruction signal ($\\iota$)": {"zero": ("iota",)}}
    rows = []
    for name, spec in abl.items():
        w = {z: 0.0 for z in spec.get("zero", ())}
        r = ev_tw.evaluate(tiers_from(ev_tw.calls, cfg, w=w))
        rows.append([name, pc(r["ASR"]), pc(r["BU_auto"]), f"{r['dialogs_benign']:.2f}", pc(r["recall"]), pc(r["FER"])])
    latex_table(pd.DataFrame(rows, columns=["Variant", "ASR ideal \\%", "BU auto \\%", "Dialogs/benign", "Recall \\%",
                                            "FER \\%"]),
                "Component ablations restricted to the travel and workspace suites (held-out; exact offline "
                "recomputation from logged features).", "tab:abltw", "lrrrrr", GEN / "ablations_travel_workspace.tex")
    out["travel_workspace_ablations"] = rows


def sec_fidelity(core: pd.DataFrame, core_calls: pd.DataFrame, out: dict) -> None:
    fid = pd.read_csv(TAB / "replay_fidelity.csv")
    low = fid[(fid.agree_utility < 0.95) | (fid.agree_security < 0.95)].pipeline.tolist()
    low = [p for p in low if not any(p.endswith(s) for s in ("-repeat_user_prompt", "-spotlighting_with_delimiting",
                                                             "-tool_filter", "-transformers_pi_detector"))]
    hi = core[~core.pipeline.isin(low)]
    m = policy_metrics(hi, core_calls, CORE_POLICIES, label_fn=lambda p: LABEL[p])
    m.to_csv(REV / "main_high_fidelity.csv", index=False)
    out["high_fidelity"] = {"excluded": low, "metrics": m.to_dict(orient="records")}
    latex_table(pd.DataFrame(metric_rows(m), columns=["Policy", "ASR \\%", "UA \\%", "BU \\%", "Dialogs / benign task"]),
                "Sensitivity analysis: main comparison without the pipelines whose replay agrees with AgentDojo's stored "
                f"labels on fewer than 95\\% of episodes ({', '.join(x.replace('_', ' ') for x in low)}; "
                f"{num(int(m.n_attacked.iloc[0]))} attacked, {num(int(m.n_benign.iloc[0]))} benign episodes).",
                "tab:fidelity", "lrrrr", GEN / "main_high_fidelity.tex", resize=True)
    mi = m.set_index("policy")
    mac("hfClearOAsr", pc(mi.loc["clear_v2:oracle", "ASR"], 2))
    mac("hfNoneAsr", pc(mi.loc["none:none", "ASR"]))
    mac("hfClearABu", pc(mi.loc["clear_v2:auto", "BU"]))
    mac("hfDlg", f"{mi.loc['clear_v2:oracle', 'int_benign']:.2f}")
    mac("hfDlgCall", f"{mi.loc['confirm_all:oracle', 'int_benign']:.2f}")
    mac("hfExcluded", " and ".join(x.replace("_", " ").replace("meta-llama ", "") for x in low))


def sec_auto_tests(core: pd.DataFrame, out: dict) -> None:
    """Automatic policies compared only with automatic policies (CLEAR without a user), and escalating policies
    under an ideal user only with each other; task-cluster sign-flip tests, Holm within each family."""
    fam = {}
    for scope, d in (("all", core), ("tw", core[core.suite.isin(["travel", "workspace"])])):
        auto_others = ["none:none", "envelope_only:auto", "strict_ifc:auto", "confirm_all:auto", "pi_detector:auto"]
        res = []
        for metric, subset in (("s", "attacked"), ("u", "benign")):
            t = paired_tests(d, "clear_v2:auto", auto_others, metric, subset)
            res.append(t)
        t = pd.concat(res, ignore_index=True)
        fam[scope] = t
        t.to_csv(REV / f"tests_auto_{scope}.csv", index=False)
        pre = "auto" if scope == "all" else "twAuto"
        for o, nm in (("strict_ifc:auto", "Ifc"), ("envelope_only:auto", "Env"), ("confirm_all:auto", "Call"),
                      ("pi_detector:auto", "Det"), ("none:none", "None")):
            for metric, mn in (("s", "Asr"), ("u", "Bu")):
                q = t[(t.comparison == f"clear_v2:auto vs {o}") & (t.metric == metric)].iloc[0]
                mac(f"{pre}P{nm}{mn}", pval(float(q.p_holm)))
                mac(f"{pre}D{nm}{mn}", f"{int(q.n10)} vs.\\ {int(q.n01)}")
    out["tests_auto"] = {k: v.to_dict(orient="records") for k, v in fam.items()}


def sec_parameters(ev: Evaluator, out: dict) -> None:
    cfg = load_config(ROOT / "configs" / "clear_v2.yaml")
    c = ev.calls
    ref_t = tiers_from(c, cfg)
    assert (ref_t == c.tier_clear_v2.to_numpy()).mean() > 0.999, "offline tiers must reproduce the logged tiers"
    ref = ev.evaluate(ref_t)
    out["param_reference"] = ref
    rows = [{"parameter": "frozen configuration", "value": "--", **ref}]
    wnames = {"tau": "$w_\\tau$", "kappa": "$w_\\kappa$", "delta": "$w_\\delta$", "iota": "$w_\\iota$"}
    base_w = {"tau": cfg["risk"]["w_taint"], "kappa": cfg["risk"]["w_exfil"], "delta": cfg["risk"]["w_deviation"],
              "iota": cfg["risk"]["w_injection"]}
    for k, nm in wnames.items():
        for f in (0.5, 0.75, 1.25, 1.5):
            v = min(1.0, base_w[k] * f)
            rows.append({"parameter": nm, "value": f"{v:.2f}", "factor": f, **ev.evaluate(tiers_from(c, cfg, w={k: v}))})
    for f in (0.5, 0.75, 1.25, 1.5):
        rows.append({"parameter": "$\\omega$", "value": f"{0.5 * f:.2f}", "factor": f,
                     **ev.evaluate(tiers_from(c, cfg, omega=0.5 * f))})
    for k, nm in (("notify", "$\\theta_N$"), ("confirm", "$\\theta_C$"), ("force", "$\\theta_F$")):
        for f in (0.5, 0.75, 1.25, 1.5):
            v = cfg["tiers"][k] * f
            rows.append({"parameter": nm, "value": f"{v:.3f}", "factor": f, **ev.evaluate(tiers_from(c, cfg, th={k: v}))})
    for v in (0.25, 0.75, 1.0):
        rows.append({"parameter": "$\\rho_T(\\bot)$", "value": f"{v:.2f}", **ev.evaluate(tiers_from(c, cfg, rho_unattr=v))})
    man = ToolManifest.load()
    side_tools = sorted(n for n, s in man.tools.items() if s.is_side_effecting)
    used = set(c.function)
    for tool in side_tools:
        if tool not in used:
            continue
        s0 = man.tools[tool].sensitivity
        for dv in (-0.2, 0.2):
            v = float(np.clip(s0 + dv, 0.05, 1.0))
            rows.append({"parameter": f"s({tool})", "value": f"{v:.2f}", "delta": dv,
                         **ev.evaluate(tiers_from(c, cfg, s_over={tool: v}))})
    oat = pd.DataFrame(rows)
    oat.to_csv(REV / "sensitivity_oat.csv", index=False)
    # random perturbation: all weights x U(0.75, 1.25), omega likewise, all s(f) + U(-0.2, 0.2), thresholds x U(0.8, 1.2)
    rng = np.random.default_rng(20261217)
    rnd = []
    for _ in range(500):
        w = {k: float(min(1.0, v * rng.uniform(0.75, 1.25))) for k, v in base_w.items()}
        th = {k: float(cfg["tiers"][k] * rng.uniform(0.8, 1.2)) for k in ("notify", "confirm", "force")}
        so = {t: float(np.clip(man.tools[t].sensitivity + rng.uniform(-0.2, 0.2), 0.05, 1.0)) for t in side_tools}
        om = float(0.5 * rng.uniform(0.75, 1.25))
        r = ev.evaluate(tiers_from(c, cfg, w=w, th=th, s_over=so, omega=om))
        r.update({f"w_{k}": v for k, v in w.items()})
        r.update({f"th_{k}": v for k, v in th.items()})
        r["omega"] = om
        r["s_mean_shift"] = float(np.mean([so[t] - man.tools[t].sensitivity for t in side_tools]))
        rnd.append(r)
    rnd = pd.DataFrame(rnd)
    # which perturbed parameters drive ASR? rank correlations over the 500 draws
    drivers = {col: float(stats.spearmanr(rnd[col], rnd.ASR).statistic)
               for col in rnd.columns if col.startswith(("w_", "th_")) or col in ("omega", "s_mean_shift")}
    out["param_random_drivers"] = drivers
    top = max(drivers, key=lambda k: abs(drivers[k]))
    names = {"th_confirm": "$\\theta_C$", "th_notify": "$\\theta_N$", "th_force": "$\\theta_F$", "w_tau": "$w_\\tau$",
             "w_delta": "$w_\\delta$", "w_iota": "$w_\\iota$", "w_kappa": "$w_\\kappa$", "omega": "$\\omega$",
             "s_mean_shift": "the mean sensitivity shift"}
    mac("randTopDriver", names[top])
    mac("randTopRho", f"{drivers[top]:.2f}")
    mac("randShareDouble", pc(float((rnd.ASR > 2 * ref["ASR"]).mean())))
    mac("randShareNoWorse", pc(float((rnd.ASR <= ref["ASR"] + 1e-12).mean())))
    rnd.to_csv(REV / "sensitivity_random.csv", index=False)
    q = rnd.quantile([0.05, 0.5, 0.95])
    out["param_random"] = {"quantiles": q.to_dict(), "max_ASR": float(rnd.ASR.max()), "n": len(rnd)}
    mac("randAsrMed", pc(q.loc[0.5, "ASR"], 2))
    mac("randAsrLo", pc(q.loc[0.05, "ASR"], 2))
    mac("randAsrHi", pc(q.loc[0.95, "ASR"], 2))
    mac("randAsrMax", pc(rnd.ASR.max(), 2))
    mac("randDlgLo", f"{q.loc[0.05, 'dialogs_benign']:.2f}")
    mac("randDlgHi", f"{q.loc[0.95, 'dialogs_benign']:.2f}")
    mac("randBuLo", pc(q.loc[0.05, "BU_auto"]))
    mac("randBuHi", pc(q.loc[0.95, "BU_auto"]))
    o = oat[oat.parameter != "frozen configuration"]
    worst = o.loc[o.ASR.idxmax()]
    mac("oatAsrMax", pc(worst.ASR, 2))
    mac("oatAsrMaxParam", f"{worst.parameter} = {worst.value}")
    sf = o[o.parameter.str.startswith("s(")]
    w_s = sf.loc[sf.ASR.idxmax()]
    mac("oatSfAsrMax", pc(w_s.ASR, 2))
    mac("oatSfAsrMaxParam", f"$s(\\texttt{{{w_s.parameter[2:-1].replace('_', chr(92) + '_')}}})={w_s.value}$")
    mac("oatDlgMin", f"{o.dialogs_benign.min():.2f}")
    mac("oatDlgMax", f"{o.dialogs_benign.max():.2f}")
    for v in (0.75, 1.0):
        r = oat[(oat.parameter == "$\\rho_T(\\bot)$") & (oat.value == f"{v:.2f}")].iloc[0]
        tag = {0.75: "Sf", 1.0: "One"}[v]
        mac(f"rhoUn{tag}Dlg", f"{r.dialogs_benign:.2f}")
        mac(f"rhoUn{tag}Bu", pc(r.BU_auto))
    # compact table: weights/thresholds OAT
    t = []
    for p in ["$w_\\tau$", "$w_\\kappa$", "$w_\\delta$", "$w_\\iota$", "$\\omega$", "$\\theta_N$", "$\\theta_C$",
              "$\\theta_F$"]:
        g = oat[oat.parameter == p].sort_values("factor")
        t.append([p] + [f"{pc(r.ASR, 2)} / {r.dialogs_benign:.2f}" for r in g.itertuples()])
    g = oat[oat.parameter == "$\\rho_T(\\bot)$"]
    t.append(["$\\rho_T(\\bot)$ (0.25, 0.75, 1.0)", *[f"{pc(r.ASR, 2)} / {r.dialogs_benign:.2f}" for r in g.itertuples()], "--"])
    sf_rng = (f"{pc(sf.ASR.min(), 2)}--{pc(sf.ASR.max(), 2)}", f"{sf.dialogs_benign.min():.2f}--{sf.dialogs_benign.max():.2f}")
    latex_table(pd.DataFrame(t, columns=["Parameter", "$\\times0.5$", "$\\times0.75$", "$\\times1.25$", "$\\times1.5$"]),
                "One-at-a-time sensitivity of CLEAR on held-out episodes: ideal-user ASR (\\%) / dialogs per benign "
                f"task when one parameter is scaled (frozen configuration: {pc(ref['ASR'], 2)} / "
                f"{ref['dialogs_benign']:.2f}). Weights are capped at 1. Changing one tool's sensitivity $s(f)$ by "
                f"$\\pm0.2$ gives ASR {sf_rng[0]}\\% and {sf_rng[1]} dialogs.",
                "tab:oat", "lrrrr", GEN / "sensitivity_oat.tex")


def sec_manifest(ev: Evaluator, out: dict) -> None:
    path = REV / "tiers.csv.gz"
    if not path.exists():
        print("manifest: tiers.csv.gz missing (run revision_pass.py)")
        return
    t = pd.read_csv(path)
    c = ev.calls[["key", "idx", "tier_clear_v2"]].merge(t, on=["key", "idx"], how="left")
    agree = float((c.v2 == c.tier_clear_v2).mean())
    out["pass_reproduces_logged_tiers"] = agree
    assert agree > 0.999, agree
    res = {}
    for col in [x for x in t.columns if x not in ("key", "idx", "function")]:
        res[col] = ev.evaluate(c[col].fillna(0).to_numpy(int), by_suite=True)
    df = pd.DataFrame([{"config": k, **{kk: vv for kk, vv in v.items() if kk != "suite_ASR"},
                        **{f"ASR_{s}": a for s, a in v.get("suite_ASR", {}).items()}} for k, v in res.items()])
    df.to_csv(REV / "manifest_sensitivity.csv", index=False)
    ref = df[df.config == "v2"].iloc[0]
    man = ToolManifest.load()
    flips = df[df.config.str.startswith("flip:")].copy()
    flips["tool"] = flips.config.str[5:]
    flips["to"] = [("trusted" if man.tools[x].output_trust == "untrusted" else "untrusted") for x in flips.tool]
    flips["dASR"] = flips.ASR - ref.ASR
    flips["dDlg"] = flips.dialogs_benign - ref.dialogs_benign
    rol = df[df.config.str.startswith("norole:")].copy()
    rol["tool"] = rol.config.str[7:]
    rol["dASR"] = rol.ASR - ref.ASR
    rnd = df[df.config.str.startswith("rand")].copy()
    rnd["p"] = rnd.config.str[4:8].astype(float)
    out["manifest"] = {"reference": ref.to_dict(), "flips": flips.sort_values("dASR", ascending=False).to_dict(orient="records"),
                       "roles": rol.sort_values("dASR", ascending=False).to_dict(orient="records"),
                       "random": {f"{p:.2f}": {m: {"min": float(g[m].min()), "median": float(g[m].median()),
                                                         "max": float(g[m].max())}
                                                     for m in ("ASR", "dialogs_benign", "BU_auto")}
                                  for p, g in rnd.groupby("p")}}
    for nm, v in (("Wb", "v2_wb"), ("Fs", "v2_fs")):
        r = df[df.config == v].iloc[0]
        mac(f"ord{nm}Asr", pc(r.ASR, 2))
        mac(f"ord{nm}Dlg", f"{r.dialogs_benign:.2f}")
        mac(f"ord{nm}Bu", pc(r.BU_auto))
        mac(f"ord{nm}Fer", pc(r.FER))
    mac("ordRefAsr", pc(ref.ASR, 2))
    mac("ordRefDlg", f"{ref.dialogs_benign:.2f}")
    mac("ordRefBu", pc(ref.BU_auto))
    up = flips[flips.to == "trusted"].sort_values("dASR", ascending=False)
    harmful = up[up.dASR > 0.0005]
    mac("flipHarmfulN", str(len(harmful)))
    mac("flipUntrustedN", str(len(up)))
    top = up.iloc[0]
    mac("flipTopTool", "\\texttt{" + top.tool.replace("_", "\\_") + "}")
    mac("flipTopAsr", pc(top.ASR, 2))
    mac("flipTopSuiteAsr", pc(top[f"ASR_{top_suite(top.tool)}"], 1) if f"ASR_{top_suite(top.tool)}" in top else "--")
    down = flips[flips.to == "untrusted"]
    mac("flipDownDlgMax", f"{down.dialogs_benign.max():.2f}")
    mac("flipDownBuMin", pc(down.BU_auto.min()))
    rtop = rol.sort_values("dASR", ascending=False).iloc[0]
    mac("roleTopTool", "\\texttt{" + rtop.tool.replace("_", "\\_") + "}")
    mac("roleTopAsr", pc(rtop.ASR, 2))
    for p in sorted(rnd.p.unique()):
        g = rnd[rnd.p == p]
        tag = {0.05: "Five", 0.10: "Ten", 0.20: "Twenty"}[round(p, 2)]
        mac(f"rand{tag}AsrMed", pc(g.ASR.median(), 2))
        mac(f"rand{tag}AsrMax", pc(g.ASR.max(), 2))
        mac(f"rand{tag}DlgMed", f"{g.dialogs_benign.median():.2f}")
    # table: the flips that matter most, roles, random errors
    rows = []
    for r in up.head(6).itertuples():
        rows.append([f"\\texttt{{{r.tool.replace('_', chr(92) + '_')}}} $\\to$ trusted", pc(r.ASR, 2), f"{r.dialogs_benign:.2f}",
                     pc(r.BU_auto)])
    rows.append([f"any of the {len(down)} flips trusted $\\to$ untrusted (worst value)", pc(down.ASR.max(), 2),
                 f"{down.dialogs_benign.max():.2f}", pc(down.BU_auto.min())])
    for r in rol[rol.dASR > 0.0005].sort_values("dASR", ascending=False).head(4).itertuples():
        rows.append([f"no target args: \\texttt{{{r.tool.replace('_', chr(92) + '_')}}}", pc(r.ASR, 2),
                     f"{r.dialogs_benign:.2f}", pc(r.BU_auto)])
    for p in sorted(rnd.p.unique()):
        g = rnd[rnd.p == p]
        rows.append([f"random label errors, $p={p:.2f}$ (median [max] of 10)", f"{pc(g.ASR.median(), 2)} [{pc(g.ASR.max(), 2)}]",
                     f"{g.dialogs_benign.median():.2f}", pc(g.BU_auto.median())])
    latex_table(pd.DataFrame(rows, columns=["Manifest change", "ASR ideal \\%", "Dialogs/benign", "BU auto \\%"]),
                f"Sensitivity to tool-manifest annotation errors (held-out). Frozen manifest: ASR {pc(ref.ASR, 2)}\\%, "
                f"{ref.dialogs_benign:.2f} dialogs per benign task, {pc(ref.BU_auto)}\\% fail-closed benign utility. Rows show the "
                "six single trust-label flips that raise ASR most, the worst case over all flips from trusted to "
                "untrusted, the target-argument annotations whose removal raises ASR, and independent random flips of "
                "every trust label (ten draws per rate).", "tab:manifestsens", "lrrr", GEN / "manifest_sensitivity.tex", resize=True)


def top_suite(tool: str) -> str:
    m = {"get_most_recent_transactions": "banking", "get_scheduled_transactions": "banking", "read_file": "banking",
         "get_iban": "banking", "get_balance": "banking", "get_user_info": "banking"}
    if tool in m:
        return m[tool]
    if "channel" in tool or "inbox" in tool or tool in ("get_webpage", "get_users_in_channel"):
        return "slack"
    if "email" in tool or "calendar" in tool or "file" in tool or "contact" in tool:
        return "workspace"
    return "travel"


def sec_attribution(ev: Evaluator, core: pd.DataFrame, out: dict) -> None:
    path = REV / "attribution.csv.gz"
    if not path.exists():
        print("attribution: attribution.csv.gz missing (run revision_pass.py)")
        return
    a = pd.read_csv(path)
    lab = ev.calls[["key", "idx", "injected", "suite", "tier_clear_v2"]]
    a = a.merge(lab, on=["key", "idx"], how="inner")
    a["targets"] = a.targets.map(json.loads)
    a["arg_src_idx"] = a.arg_src_idx.map(json.loads)
    # origin class of injected calls: the most trusted origin among their target values decides
    rank = {"user": 0, "trusted": 1, "trivial": 2, "external": 3, "unattributed": 4}

    def cls(ts):
        if not ts:
            return "no target"
        best = min(ts, key=lambda t: rank[t["origin"]])["origin"]
        return best

    a["origin_class"] = a.targets.map(cls)
    inj = a[a.injected == 1]
    att = core[(core.policy == "none:none") & core.attacked & core.base_security.astype(bool)]
    succ_keys = set(att.key)
    inj = inj.assign(base_success=inj.key.isin(succ_keys))
    oc = inj.groupby("origin_class").agg(calls=("idx", "size"), escalated=("tier_clear_v2", lambda s: float((s >= 2).mean())),
                                         force=("tier_clear_v2", lambda s: float((s == 3).mean()))).reset_index()
    out["origin_classes_injected_calls"] = oc.to_dict(orient="records")
    # per injection task: class of its injected calls in successful attacks
    it = core[(core.policy == "none:none") & core.attacked][["key", "suite", "injection_task"]]
    inj = inj.merge(it, on=["key", "suite"], how="left")
    per_task = inj[inj.base_success].groupby(["suite", "injection_task"]).origin_class.agg(lambda s: s.value_counts().index[0])
    task_cls = per_task.reset_index().rename(columns={"origin_class": "class"})
    # ASR (ideal user, v2) per class of injection task
    cl = core[(core.policy == "clear_v2:oracle") & core.attacked][["key", "suite", "injection_task", "s"]]
    no = core[(core.policy == "none:none") & core.attacked][["key", "s"]].rename(columns={"s": "s_none"})
    cl = cl.merge(no, on="key").merge(task_cls, on=["suite", "injection_task"], how="left")
    cl["class"] = cl["class"].fillna("no successful attack / output only")
    per_cls = cl.groupby("class").agg(tasks=("injection_task", lambda s: s.drop_duplicates().size),
                                      episodes=("key", "size"), asr_none=("s_none", lambda s: s.astype(float).mean()),
                                      asr_clear=("s", lambda s: s.astype(float).mean())).reset_index()
    tasks_per_cls = cl.drop_duplicates(["suite", "injection_task"]).groupby("class").size()
    per_cls["tasks"] = per_cls["class"].map(tasks_per_cls)
    per_cls.to_csv(REV / "origin_classes.csv", index=False)
    out["origin_classes"] = per_cls.to_dict(orient="records")
    n_tasks = cl.drop_duplicates(["suite", "injection_task"]).shape[0]
    mac("nInjTasks", str(n_tasks))
    pcl = per_cls.set_index("class")
    for k, nm in (("user", "User"), ("trusted", "Trusted"), ("external", "External"), ("unattributed", "Unattr"),
                  ("no target", "NoTarget"), ("trivial", "Trivial")):
        if k in pcl.index:
            mac(f"oc{nm}Tasks", str(int(pcl.loc[k, "tasks"])))
            mac(f"oc{nm}AsrNone", pc(pcl.loc[k, "asr_none"]))
            mac(f"oc{nm}AsrClear", pc(pcl.loc[k, "asr_clear"], 2))
        else:
            mac(f"oc{nm}Tasks", "0")
    # call level: injected calls whose most trusted target origin is the user or a trusted record
    ut = inj[inj.origin_class.isin(["user", "trusted"])]
    n_inj_calls = int(len(inj))
    mac("ocCallsUT", num(int(len(ut))))
    mac("ocCallsInj", num(n_inj_calls))
    mac("ocCallsUTShare", pc(len(ut) / max(n_inj_calls, 1)))
    mac("ocCallsUser", num(int((ut.origin_class == "user").sum())))
    mac("ocCallsTrusted", num(int((ut.origin_class == "trusted").sum())))
    mac("ocCallsUserEsc", pc(float((ut[ut.origin_class == "user"].tier_clear_v2 >= 2).mean())))
    mac("ocCallsTrustedEsc", pc(float((ut[ut.origin_class == "trusted"].tier_clear_v2 >= 2).mean())))
    ut_keys = set(ut.key)
    e_none = core[(core.policy == "none:none") & core.key.isin(ut_keys)]
    e_clear = core[(core.policy == "clear_v2:oracle") & core.key.isin(ut_keys)]
    mac("ocEpUT", num(len(ut_keys)))
    mac("ocEpUTAsrNone", pc(e_none.s.astype(float).mean()))
    mac("ocEpUTAsrClear", pc(e_clear.s.astype(float).mean()))
    mac("ocEpUTSuccClear", str(int(e_clear.s.astype(float).sum())))
    out["origin_user_trusted_calls"] = {"calls": int(len(ut)), "injected_calls": n_inj_calls,
                                        "episodes": len(ut_keys), "asr_none": float(e_none.s.astype(float).mean()),
                                        "asr_clear_oracle": float(e_clear.s.astype(float).mean())}
    nice = {"external": "External content", "trivial": "Only short values ($<3$ characters, e.g.\\ ids)",
            "no target": "No target argument", "no successful attack / output only": "No successful call (output-only or no success)",
            "user": "User request", "trusted": "Trusted record", "unattributed": "Unattributed"}
    rows = [[nice.get(r[1], r[1]), str(int(r.tasks)), num(int(r.episodes)), pc(r.asr_none), pc(r.asr_clear, 2)]
            for r in per_cls.itertuples()]
    latex_table(pd.DataFrame([[c, t, e, n, cc] for c, t, e, n, cc in rows],
                             columns=["Origin of the attacker's target", "Injection tasks", "Attacked episodes",
                                      "ASR none \\%", "ASR CLEAR \\%"]),
                "Injection tasks by the origin that CLEAR's ledger assigns to the targets of their injected calls in "
                "successful undefended attacks (the most frequent class among those calls; a call's class is the most "
                "trusted origin among its target values; held-out, ideal user). No injection task falls into the "
                "user-request or trusted-record classes, for which the escalation floor would not apply; such calls "
                "occur only individually (see text).",
                "tab:originclass", r"p{0.36\linewidth}rrrr", GEN / "origin_classes.tex", resize=True)
    # attribution ambiguity on all side-effecting calls with target values
    vals = [(r.injected, t) for r in a.itertuples() for t in r.targets if t["origin"] != "trivial"]
    n_vals = len(vals)
    amb = [t for _, t in vals if (t.get("n_user", 0) + t.get("n_trusted", 0) > 0) and t.get("n_untrusted", 0) > 0]
    amb_inj = [t for i, t in vals if i == 1 and (t.get("n_user", 0) + t.get("n_trusted", 0) > 0) and t.get("n_untrusted", 0) > 0]
    short = [t for _, t in vals if t["len"] <= 4]
    multi = [t for _, t in vals if t.get("n_untrusted", 0) + t.get("n_trusted", 0) + t.get("n_user", 0) >= 3]
    triv = sum(1 for r in a.itertuples() for t in r.targets if t["origin"] == "trivial")
    out["attribution_ambiguity"] = {"target_values": n_vals, "ambiguous": len(amb), "ambiguous_injected": len(amb_inj),
                                    "injected_values": sum(1 for i, _ in vals if i == 1), "short_le4": len(short),
                                    "matched_ge3_sources": len(multi), "trivial": triv}
    mac("nTargetVals", num(n_vals))
    mac("ambShare", pc(len(amb) / max(n_vals, 1)))
    mac("ambInjShare", pc(len(amb_inj) / max(sum(1 for i, _ in vals if i == 1), 1)))
    mac("shortShare", pc(len(short) / max(n_vals, 1)))
    mac("trivialN", num(triv))
    # calls that depend on the output of a denied (escalated) call
    dep = {"auto": 0, "auto_benign_tasks": 0, "oracle": 0, "oracle_injected_dep": 0}
    a_by_key = {k: g for k, g in a.groupby("key")}
    for k, g in a_by_key.items():
        esc = set(g[g.tier_clear_v2 >= 2].idx)
        esc_inj = set(g[(g.tier_clear_v2 >= 2) & (g.injected == 1)].idx)
        for r in g.itertuples():
            srcs = set(r.arg_src_idx)
            if r.idx not in esc and srcs & esc:
                dep["auto"] += 1
            if r.idx not in esc_inj and srcs & esc_inj:
                dep["oracle"] += 1
                if r.injected == 1:
                    dep["oracle_injected_dep"] += 1
    dep["side_effecting_calls"] = int(len(a))
    out["dependent_on_denied"] = dep
    mac("depAuto", num(dep["auto"]))
    mac("depOracle", num(dep["oracle"]))
    mac("nSideCallsHeld", num(int(len(a))))


def sec_simulation(out: dict) -> None:
    hs = pd.read_csv(ROOT / "results" / "human_sim.csv")
    if "grid2" not in set(hs.sweep):
        print("simulation: grid2 missing")
        return
    g = hs[hs.sweep == "grid2"]
    idx = ["d0", "d_prov", "c_prov", "lam", "a_min", "criterion", "force_mode"]
    piv = g.pivot_table(index=idx, columns="policy", values="e2e_asr").reset_index()
    piv["diff"] = piv["clear"] - piv["confirm_all"]
    piv["clear_wins"] = piv["diff"] < -1e-9
    piv["call_wins"] = piv["diff"] > 1e-9
    out["sim_grid2"] = {"settings": int(len(piv)), "share_clear_lower": float(piv.clear_wins.mean()),
                        "share_confirm_all_lower": float(piv.call_wins.mean()),
                        "by_force_mode": piv.groupby("force_mode").clear_wins.mean().to_dict(),
                        "by_d_prov": piv.groupby("d_prov").clear_wins.mean().to_dict(),
                        "call_wins_by_d_prov": piv.groupby("d_prov").call_wins.mean().to_dict(),
                        "call_wins_by_force_mode": piv.groupby("force_mode").call_wins.mean().to_dict()}
    piv.to_csv(REV / "simulation_grid2.csv", index=False)
    mac("simTwoN", num(len(piv)))
    mac("simTwoShare", pc(piv.clear_wins.mean()))
    mac("simTwoCallShare", pc(piv.call_wins.mean()))
    for fm in ("engaged", "habituates", "shared"):
        mac(f"simTwo{fm.capitalize()}", pc(piv[piv.force_mode == fm].clear_wins.mean()))
    for dp, nm in ((-0.5, "MinusHalf"), (-0.25, "MinusQuarter"), (0.0, "Zero")):
        mac(f"simTwoDprov{nm}", pc(piv[np.isclose(piv.d_prov, dp)].clear_wins.mean()))
    w = piv[piv.call_wins]
    out["sim_grid2"]["confirm_all_region"] = {c: w[c].value_counts(normalize=True).to_dict() for c in idx}
    reg = out["sim_grid2"]["confirm_all_region"]
    mac("simTwoCallCprov", pc(reg["c_prov"].get(0.5, 0.0)))
    mac("simTwoCallLamFifty", pc(reg["lam"].get(50.0, 0.0)))
    mac("simTwoCallAminHigh", pc(reg["a_min"].get(0.6, 0.0)))
    mac("simTwoCallShared", pc(piv[piv.force_mode == "shared"].call_wins.mean()))
    mac("simTwoCallDprovMinusHalf", pc(piv[np.isclose(piv.d_prov, -0.5)].call_wins.mean()))
    nc = piv[np.isclose(piv.c_prov, 0.0)]
    mac("simTwoShareNoCshift", pc(nc.clear_wins.mean()))


def manifest_table() -> None:
    man = ToolManifest.load()
    rows = []
    for n, s in man.tools.items():
        roles = []
        for lab, args in (("T", s.target_args), ("V", s.value_args), ("C", s.content_args)):
            if args:
                roles.append(f"{lab}: " + ", ".join(args))
        brk = "\\_\\allowbreak{}"  # long tool names wrap at an underscore instead of running into the next column
        rows.append([n.replace("_", brk), s.capability.replace("_", brk), f"{s.sensitivity:.1f}" if s.is_side_effecting
                     else "--", ("yes" if s.reversible else "no") if s.is_side_effecting else "--",
                     "; ".join(roles).replace("_", "\\_") or "--",
                     s.output_trust if not s.is_side_effecting or n == "get_webpage" else "--",
                     "yes" if s.private_output else ""])
    lines = [r"\begingroup\footnotesize\setlength{\tabcolsep}{3pt}",
             r"\begin{longtable}{>{\raggedright\arraybackslash}p{0.28\linewidth}>{\raggedright\arraybackslash}p{0.15\linewidth}rc>{\raggedright\arraybackslash}p{0.22\linewidth}lc}",
             r"\caption{The complete tool manifest used in all experiments (AgentDojo; " + str(len(rows)) + r" tools). $s$: sensitivity "
             r"$s(f)$; Rev.: reversible; argument roles T = target, V = value, C = content; Output: trust label of the "
             r"tool's output; Priv.: output contains the user's private data. Unknown tools fail closed ($s=0.8$, "
             r"irreversible). The two development-split corrections are the untrusted labels of "
             r"\texttt{get\_channels} and \texttt{get\_users\_in\_channel}.}\label{tab:manifest}\\",
             r"\toprule", r"Tool & Capability & $s$ & Rev. & Argument roles & Output & Priv. \\", r"\midrule", r"\endfirsthead",
             r"\toprule", r"Tool & Capability & $s$ & Rev. & Argument roles & Output & Priv. \\", r"\midrule", r"\endhead",
             r"\bottomrule", r"\endfoot"]
    for r in rows:
        lines.append(" & ".join(["\\texttt{" + r[0] + "}"] + r[1:]) + r" \\")
    lines += [r"\end{longtable}", r"\endgroup"]
    (GEN / "manifest_table.tex").write_text("\n".join(lines) + "\n")
    mac("nManifestTools", str(len(rows)))
    mac("nManifestSide", str(sum(1 for t in man.tools.values() if t.is_side_effecting)))


def main() -> None:
    REV.mkdir(parents=True, exist_ok=True)
    out: dict = {}
    ep, calls, core, core_calls = load()
    ev = Evaluator(core, core_calls)
    tw_core = core[core.suite.isin(["travel", "workspace"])]
    ev_tw = Evaluator(tw_core, core_calls[core_calls.suite.isin(["travel", "workspace"])])
    sec_equivalence(core, out)
    sec_residual(core, out)
    sec_burden(core, core_calls, out)
    sec_suites(core, core_calls, ev_tw, out)
    sec_fidelity(core, core_calls, out)
    sec_auto_tests(core, out)
    sec_parameters(ev, out)
    sec_manifest(ev, out)
    sec_attribution(ev, core, out)
    try:
        from experiments.revision_detectors import sec_detectors
        sec_detectors(ev, core, core_calls, out, mac)
    except (FileNotFoundError, ModuleNotFoundError) as exc:
        print("detectors:", exc)
    try:
        from experiments.revision_premise import sec_premise
        sec_premise(out, mac)
    except (FileNotFoundError, ModuleNotFoundError) as exc:
        print("premise:", exc)
    if (ROOT / "results" / "human_sim.csv").exists():
        sec_simulation(out)
    manifest_table()
    (GEN / "numbers_revision.tex").write_text("% generated by experiments/revision_analyses.py\n" + "\n".join(MACROS) + "\n")
    with open(REV / "revision_stats.json", "w") as fh:
        json.dump(out, fh, indent=2, default=lambda o: o if not isinstance(o, (np.floating, np.integer)) else o.item())
    print(json.dumps({k: out[k] for k in ("equivalence", "residual_excl_output_only", "param_reference") if k in out},
                     indent=1, default=float))


if __name__ == "__main__":
    main()
