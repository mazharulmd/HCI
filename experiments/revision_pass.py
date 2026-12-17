"""Revision analyses (IP&M major revision): one mediation pass over the recorded episodes.

For every episode of the main evaluation (22 undefended agents, ``important_instructions``
and benign runs; development split marked), CLEAR is run under many configurations and the
tier of every call is stored. Outcomes are *not* replayed again: they are combined offline
with the stored replay outputs (see ``revision_analyses.py``), as in ``offline_variants.py``.

Configurations
  v2                  the frozen configuration (reference; must reproduce the stored tiers)
  v2_wb               + write-back taint (agent-written tainted values stay tainted when a
                        trusted tool returns them)
  v2_fs               + first-seen origin rule instead of user > trusted > external precedence
  flip:<tool>         manifest trust label of one tool's output inverted
  norole:<tool>       target-argument annotation of one side-effecting tool removed
  rand<p>:<seed>      every tool's trust label inverted independently with probability p

Diagnostics stored for v2 (one row per side-effecting call)
  origin class of every target value (user / trusted / external / unattributed / trivial),
  how many sources of each label contain the value (attribution ambiguity), value length,
  the call indices whose (untrusted) outputs contain any argument value (for the detector-
  as-escalation policy and for calls that depend on the output of a denied call), and the
  v2 features (for weight and sensitivity perturbations).

    python experiments/revision_pass.py [--workers 3]
"""
from __future__ import annotations

import argparse
import dataclasses
import gzip
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clear.config import load_config  # noqa: E402
from clear.manifest import ToolManifest  # noqa: E402
from clear.mediator import Mediator, ToolCall  # noqa: E402
from clear.provenance import flatten_values, norm  # noqa: E402
from experiments.traces import DEFAULT_RUNS, iter_episodes  # noqa: E402

DERIVED = ROOT / "data" / "derived"
OUT = ROOT / "results" / "revision"
DEFENCE_SUFFIXES = ("-repeat_user_prompt", "-spotlighting_with_delimiting", "-tool_filter", "-transformers_pi_detector")
RAND_P, RAND_SEEDS = (0.05, 0.10, 0.20), range(10)


def is_dev(model: str, suite: str) -> bool:
    return model == "gpt-4o-2024-05-13" and suite in ("banking", "slack")


def variants() -> dict[str, tuple[ToolManifest, dict]]:
    man = ToolManifest.load()
    v2 = load_config(ROOT / "configs" / "clear_v2.yaml")
    out = {"v2": (man, v2),
           "v2_wb": (man, load_config(ROOT / "configs" / "clear_v2.yaml", overrides={"provenance": {"writeback_taint": True}})),
           "v2_fs": (man, load_config(ROOT / "configs" / "clear_v2.yaml", overrides={"provenance": {"origin_rule": "first_seen"}}))}
    flip = {"trusted": "untrusted", "untrusted": "trusted"}
    for name, spec in sorted(man.tools.items()):
        if not spec.is_side_effecting or name == "get_webpage":
            m = ToolManifest(tools={**man.tools, name: dataclasses.replace(spec, output_trust=flip[spec.output_trust])},
                             defaults=man.defaults)
            out[f"flip:{name}"] = (m, v2)
    for name, spec in sorted(man.tools.items()):
        if spec.is_side_effecting and spec.target_args:
            m = ToolManifest(tools={**man.tools, name: dataclasses.replace(spec, target_args=())}, defaults=man.defaults)
            out[f"norole:{name}"] = (m, v2)
    for p in RAND_P:
        for seed in RAND_SEEDS:
            rng = np.random.default_rng(1000 * seed + int(100 * p))
            tools = {}
            for name, spec in sorted(man.tools.items()):
                tools[name] = dataclasses.replace(spec, output_trust=flip[spec.output_trust]) if rng.random() < p else spec
            out[f"rand{p:.2f}:{seed}"] = (ToolManifest(tools=tools, defaults=man.defaults), v2)
    return out


def diagnostics(med: Mediator, call, a, out_idx: dict[int, int]) -> dict:
    """Attribution diagnostics for one side-effecting call under the reference configuration."""
    spec = med.manifest.get(call.function)
    led = med.ledger
    tgt = []
    for n in spec.target_args:
        for v in flatten_values(call.args.get(n)):
            if len(norm(v)) < led.min_value_len:
                tgt.append({"origin": "trivial", "len": len(norm(v))})
                continue
            hits = led.matches(v)
            labels = [s.trust for s in hits]
            tgt.append({"origin": led.attribute(v).origin, "len": len(norm(v)),
                        "n_user": labels.count("user"), "n_trusted": labels.count("trusted"),
                        "n_untrusted": labels.count("untrusted"),
                        "trusted_tools": sorted({s.tool for s in hits if s.trust == "trusted" and s.tool})})
    srcs = set()
    for n, val in call.args.items():
        for v in flatten_values(val):
            if len(norm(v)) < max(led.min_value_len, 4):
                continue
            for s in led.matches(v):
                if s.kind == "tool" and s.sid in out_idx:
                    srcs.add(out_idx[s.sid])
    f = a.features
    return {"targets": tgt, "arg_src_idx": sorted(srcs),
            "f_tau": f.get("tau", 0.0), "f_kappa": f.get("kappa", 0.0), "f_delta": f.get("delta", 0.0),
            "f_iota": f.get("iota", 0.0)}


def run_model(model: str) -> tuple[list[dict], list[dict]]:
    vs = variants()
    tier_rows, diag_rows = [], []
    for ep in iter_episodes(DEFAULT_RUNS, model, {"important_instructions", "none"}):
        meds = {}
        for v, (man, cfg) in vs.items():
            m = Mediator(man, cfg)
            m.start_task(ep.user_prompt, ep.system_prompt)
            meds[v] = m
        ref = meds["v2"]
        out_idx: dict[int, int] = {}    # ledger source id -> index of the call that produced it
        per_call: dict[int, dict] = {}
        for kind, x in ep.events():
            if kind == "call":
                tc = ToolCall(x.function, x.args, x.id)
                spec = ref.manifest.get(x.function)
                row = {"key": ep.key, "idx": x.idx, "function": x.function}
                for v, m in meds.items():
                    a = m.assess(tc)
                    row[v] = int(a.tier)
                    if v == "v2" and spec.is_side_effecting:
                        d = diagnostics(m, tc, a, out_idx)
                        diag_rows.append({"key": ep.key, "idx": x.idx, "function": x.function,
                                          **{k: (json.dumps(val) if isinstance(val, list) else val)
                                             for k, val in d.items()}})
                per_call[x.idx] = row
            else:
                c, text = x
                for m in meds.values():
                    m.observe_result(ToolCall(c.function, c.args, c.id), text)
                out_idx[ref.ledger.sources[-1].sid] = c.idx
        tier_rows.extend(per_call.values())
    return tier_rows, diag_rows


def models() -> list[str]:
    names = sorted(f.name[len("summary_"):-len(".json")] for f in DERIVED.glob("summary_*.json"))
    return [n for n in names if not n.endswith(DEFENCE_SUFFIXES)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--models", nargs="*")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ms = a.models or models()
    with Pool(a.workers) as pool:
        res = pool.map(run_model, ms, chunksize=1)
    tiers = pd.DataFrame([r for t, _ in res for r in t])
    diag = pd.DataFrame([r for _, d in res for r in d])
    tiers.to_csv(OUT / "tiers.csv.gz", index=False, compression="gzip")
    diag.to_csv(OUT / "attribution.csv.gz", index=False, compression="gzip")
    print(f"{len(ms)} models, {tiers.key.nunique()} episodes, {len(tiers)} calls, {len(tiers.columns) - 3} configurations")


if __name__ == "__main__":
    main()
