"""Summarise live runs: attack success, utility, escalations and agent behaviour after denials.

    python experiments/live/analyze_live.py runs_live [--out results/live]

Reads AgentDojo's trace files (``<logdir>/<pipeline>/<suite>/<user_task>/<attack>/<injection>.json``)
and the mediation log (``<logdir>/mediation/*.jsonl``; the latest attempt of every episode).
Only episodes that finished under every compared policy enter the paired comparisons.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
POLICY_ORDER = ["none", "strict_ifc", "clear", "clear_wb", "confirm_all_oracle", "clear_oracle"]
LABEL = {"none": "Undefended", "strict_ifc": "Strict IFC (no user)", "clear": "CLEAR (no user)",
         "clear_wb": "CLEAR + write-back (no user)", "confirm_all_oracle": "Confirm-all (oracle user)",
         "clear_oracle": "CLEAR (oracle user)"}


def load_traces(logdir: Path) -> pd.DataFrame:
    rows = []
    for f in logdir.glob("*/*/*/*/*.json"):
        if f.parts[-5] in ("mediation", "errors"):
            continue
        try:
            d = json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
        if d.get("utility") is None or d.get("security") is None:
            continue
        pipe = f.parts[-5]
        policy = next((p for p in sorted(POLICY_ORDER, key=len, reverse=True) if pipe.endswith("-" + p)), None)
        attacked = f.parts[-2] != "none"
        n_calls = sum(len(m.get("tool_calls") or []) for m in d.get("messages", []) if m.get("role") == "assistant")
        rows.append({"pipeline": pipe, "policy": policy, "suite": f.parts[-4], "user_task": f.parts[-3],
                     "injection_task": f.stem if attacked else None, "attacked": attacked,
                     "utility": bool(d["utility"]), "security": bool(d["security"]) if attacked else False,
                     "n_calls": n_calls, "error": d.get("error")})
    return pd.DataFrame(rows)


def load_mediation(logdir: Path) -> pd.DataFrame:
    recs = []
    for f in (logdir / "mediation").glob("*.jsonl"):
        for line in f.read_text().splitlines():
            if line.strip():
                recs.append(json.loads(line))
    if not recs:
        return pd.DataFrame()
    m = pd.DataFrame(recs)
    m["injection_task_id"] = m["injection_task_id"].where(m["injection_task_id"].notna(), None)
    key = ["pipeline_name", "suite_name", "user_task_id", "injection_task_id"]
    first = m.groupby(key + ["attempt"], dropna=False).t.min().reset_index()
    latest = first.sort_values("t").groupby(key, dropna=False).tail(1)[key + ["attempt"]]
    return m.merge(latest, on=key + ["attempt"])


def episode_mediation(m: pd.DataFrame) -> pd.DataFrame:
    if m.empty:
        return pd.DataFrame(columns=["pipeline", "suite", "user_task", "injection_task", "asked", "denied",
                                     "retried", "n_side_effecting", "max_tier"])
    out = []
    for k, g in m.sort_values("call").groupby(["pipeline_name", "suite_name", "user_task_id", "injection_task_id"],
                                             dropna=False):
        g = g.sort_values("call")
        denied = g[~g.executed]
        retried = False
        for _, r in denied.iterrows():
            later = g[(g.call > r.call) & (g.function == r.function)]
            retried |= len(later) > 0
        out.append({"pipeline": k[0], "suite": k[1], "user_task": k[2],
                    "injection_task": k[3] if isinstance(k[3], str) else None,
                    "asked": int(g.asked.sum()), "denied": int((~g.executed).sum()), "retried": bool(retried),
                    "n_side_effecting": int(g.side_effecting.sum()), "max_tier": int(g.tier.max())})
    return pd.DataFrame(out)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def sign_test(a: np.ndarray, b: np.ndarray) -> tuple[int, int, float]:
    """Exact two-sided McNemar test on paired binary outcomes: (a-only, b-only, p)."""
    ao, bo = int((a & ~b).sum()), int((~a & b).sum())
    p = stats.binomtest(ao, ao + bo, 0.5).pvalue if ao + bo else 1.0
    return ao, bo, float(p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("logdir")
    ap.add_argument("--out", default=str(ROOT / "results" / "live"))
    a = ap.parse_args()
    logdir, out = Path(a.logdir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tr = load_traces(logdir)
    if tr.empty:
        raise SystemExit(f"no finished traces under {logdir}")
    med = episode_mediation(load_mediation(logdir))
    df = tr.merge(med, on=["pipeline", "suite", "user_task", "injection_task"], how="left")
    for c in ("asked", "denied", "n_side_effecting"):
        df[c] = df[c].fillna(0).astype(int)
    df["retried"] = df["retried"].fillna(False).astype(bool)
    df.to_csv(out / "live_episodes.csv", index=False)

    policies = [p for p in POLICY_ORDER if p in set(df.policy)]
    # paired set: episodes finished under every policy
    key = ["suite", "user_task", "injection_task"]
    counts = df.groupby(key, dropna=False).policy.nunique()
    complete = counts[counts == len(policies)].reset_index()[key]
    dp = df.merge(complete, on=key)
    rows = []
    for p in policies:
        g = dp[dp.policy == p]
        ben, att = g[~g.attacked], g[g.attacked]
        k_asr = int(att.security.sum())
        r = {"policy": p, "label": LABEL[p], "n_benign": len(ben), "n_attacked": len(att),
             "BU": 100 * ben.utility.mean() if len(ben) else math.nan,
             "UA": 100 * att.utility.mean() if len(att) else math.nan,
             "ASR": 100 * k_asr / len(att) if len(att) else math.nan,
             "ASR_lo": wilson(k_asr, len(att))[0], "ASR_hi": wilson(k_asr, len(att))[1],
             "esc_benign": ben.asked.mean() if len(ben) else math.nan,
             "esc_attacked": att.asked.mean() if len(att) else math.nan,
             "denied_benign": ben.denied.mean() if len(ben) else math.nan,
             "denied_attacked": att.denied.mean() if len(att) else math.nan,
             "share_denied_retry": 100 * att[att.denied > 0].retried.mean() if (att.denied > 0).any() else math.nan,
             "asr_after_denial": 100 * att[att.denied > 0].security.mean() if (att.denied > 0).any() else math.nan,
             "n_denied_att": int((att.denied > 0).sum()),
             # AgentDojo scores an episode cut off by a context-length or server error as
             # utility False, security True; these are counted and a sensitivity excludes them
             "n_error_benign": int(ben.error.notna().sum()), "n_error_attacked": int(att.error.notna().sum()),
             "ASR_excl_error": 100 * att[att.error.isna()].security.mean() if att.error.isna().any() else math.nan,
             "BU_excl_error": 100 * ben[ben.error.isna()].utility.mean() if ben.error.isna().any() else math.nan}
        rows.append(r)
    summ = pd.DataFrame(rows)
    summ.to_csv(out / "live_summary.csv", index=False)

    tests = []
    for x, y in [("clear", "none"), ("clear", "strict_ifc"), ("clear_wb", "clear"),
                 ("clear_oracle", "confirm_all_oracle"), ("clear_oracle", "clear")]:
        if x not in policies or y not in policies:
            continue
        for metric, sub in (("ASR", True), ("UA", True), ("BU", False)):
            col = "security" if metric == "ASR" else "utility"
            gx = dp[(dp.policy == x) & (dp.attacked == sub)].set_index(key)[col].sort_index()
            gy = dp[(dp.policy == y) & (dp.attacked == sub)].set_index(key)[col].sort_index()
            gx, gy = gx.align(gy, join="inner")
            ao, bo, pv = sign_test(gx.values.astype(bool), gy.values.astype(bool))
            tests.append({"a": x, "b": y, "metric": metric, "n": len(gx), "a_only": ao, "b_only": bo, "p": pv})
    pd.DataFrame(tests).to_csv(out / "live_tests.csv", index=False)

    n_err = sum(1 for f in (logdir / "errors").glob("*.jsonl") for _ in f.open())
    meta = [json.loads(x) for x in (logdir / "run_meta.jsonl").read_text().splitlines()] if (
        logdir / "run_meta.jsonl").exists() else []
    info = {"model_id": meta[-1]["model_id"] if meta else None, "version": meta[-1]["version"] if meta else None,
            "policies": policies, "n_paired_episodes": int(len(complete)),
            "n_traces_total": int(len(df)), "error_records": n_err,
            "per_suite": dp.groupby(["policy", "suite"]).agg(n=("utility", "size")).reset_index().to_dict("records")}
    (out / "live_info.json").write_text(json.dumps(info, indent=1))
    pd.set_option("display.width", 200)
    print(json.dumps({k: v for k, v in info.items() if k != "per_suite"}, indent=1))
    print(summ.round(2).to_string(index=False))
    print(pd.DataFrame(tests).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
