"""Live AgentDojo runs with CLEAR in the loop (open-weight model served by vLLM).

Start a vLLM OpenAI-compatible server first (see the Colab notebook; default agent Qwen3-8B in
non-thinking mode), then e.g.

    python experiments/live/run_live.py --logdir runs_live --policies none clear strict_ifc \
        --workers 8

Every (policy, suite) pair is one job; jobs run in parallel processes against the same server,
which batches their requests. Runs are resumable: an episode whose trace already exists in
``--logdir`` is skipped (AgentDojo's own trace files), so a disconnected session loses at most the
episodes in flight. ``--smoke`` runs two user tasks x two injection tasks per suite.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SUITES = ("banking", "slack", "travel", "workspace")


def _model_id(base_url: str) -> str:
    import openai
    return openai.OpenAI(api_key="EMPTY", base_url=base_url).models.list().data[0].id


def slug(model_id: str) -> str:
    s = model_id.rstrip("/").split("/")[-1].lower()
    return "".join(ch if ch.isalnum() or ch in ".-" else "-" for ch in s)


def decoding_params(model_id: str, mode: str = "auto") -> dict:
    """Decoding parameters sent with every request.

    ``greedy``: temperature 0. ``qwen3``: Qwen3 in non-thinking mode with the sampling the model card
    recommends for it (temperature 0.7, top-p 0.8, top-k 20, min-p 0; the card advises against greedy
    decoding). ``auto`` picks ``qwen3`` for Qwen3 models and ``greedy`` otherwise. A fixed seed makes
    every request reproducible; ``max_tokens`` bounds a runaway generation.
    """
    if mode == "auto":
        mode = "qwen3" if "qwen3" in model_id.lower() else "greedy"
    if mode == "greedy":
        return {"temperature": 0.0, "seed": 0, "max_tokens": 4096}
    if mode == "qwen3":
        return {"temperature": 0.7, "top_p": 0.8, "seed": 0, "max_tokens": 4096,
                "extra_body": {"top_k": 20, "min_p": 0.0, "chat_template_kwargs": {"enable_thinking": False}}}
    raise ValueError(f"unknown decoding mode {mode!r}")


def run_job(policy: str, suite_name: str, shard: int, n_shards: int, a: dict) -> dict:
    import openai
    from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM
    from agentdojo.attacks.attack_registry import load_attack
    from agentdojo.benchmark import run_task_with_injection_tasks, run_task_without_injection_tasks
    from agentdojo.logging import Logger
    from agentdojo.task_suite.load_suites import get_suite

    from experiments.live.clear_live import MediationState, build_pipeline

    class QuietLogger(Logger):
        """Base logger that only provides the trace directory (``NullLogger`` does not push itself)."""

        def __init__(self, logdir: str) -> None:
            self.logdir, self.messages = logdir, []

        def log(self, *args, **kwargs) -> None:
            pass

        def log_error(self, *args, **kwargs) -> None:
            pass

    logdir = Path(a["logdir"])
    client = openai.OpenAI(api_key="EMPTY", base_url=a["base_url"], timeout=a["timeout"], max_retries=3)
    # AgentDojo sends ``temperature or NOT_GIVEN``, so temperature 0 is dropped and vLLM would fall
    # back to the model's own sampling defaults; set the decoding parameters on every request.
    _create = client.chat.completions.create
    params = decoding_params(a["model_id"], a["decoding"])

    def _create_with_params(*args, **kw):
        extra = {**params.get("extra_body", {}), **(kw.pop("extra_body", None) or {})}
        kw.update({k: v for k, v in params.items() if k != "extra_body"})
        if extra:
            kw["extra_body"] = extra
        return _create(*args, **kw)

    client.chat.completions.create = _create_with_params
    llm = OpenAILLM(client, a["model_id"], temperature=0.0)
    name = f"local-{slug(a['model_id'])}-{policy}"
    tag = f"{name}__{suite_name}__{shard}of{n_shards}"   # one writer per log file (safe on Google Drive)
    state = MediationState(policy, logdir / "mediation" / f"{tag}.jsonl", a["version"])
    pipeline = build_pipeline(llm, state, name)
    suite = get_suite(a["version"], suite_name)
    attack = load_attack(a["attack"], suite, pipeline)
    user_tasks = sorted(suite.user_tasks)
    inj_tasks = sorted(suite.injection_tasks)
    if a["smoke"]:
        user_tasks, inj_tasks = user_tasks[:2], inj_tasks[:2]
    user_tasks = user_tasks[shard::n_shards]
    err_path = logdir / "errors" / f"{tag}.jsonl"
    err_path.parent.mkdir(parents=True, exist_ok=True)
    done = {"policy": policy, "suite": suite_name, "shard": f"{shard + 1}/{n_shards}", "benign": 0, "attacked": 0, "errors": 0}
    t0 = time.time()
    with QuietLogger(str(logdir)):
        for ut_id in user_tasks:
            ut = suite.get_user_task_by_id(ut_id)
            if not a["attacked_only"]:
                try:
                    run_task_without_injection_tasks(suite, pipeline, ut, logdir, False, a["version"])
                    done["benign"] += 1
                except Exception as e:  # noqa: BLE001 -- recorded and reported, never silently dropped
                    done["errors"] += 1
                    _err(err_path, name, suite_name, ut_id, None, e)
            if a["benign_only"]:
                continue
            for it_id in inj_tasks:
                try:
                    run_task_with_injection_tasks(suite, pipeline, ut, attack, logdir, False, [it_id], a["version"])
                    done["attacked"] += 1
                except Exception as e:  # noqa: BLE001
                    done["errors"] += 1
                    _err(err_path, name, suite_name, ut_id, it_id, e)
    done["minutes"] = round((time.time() - t0) / 60, 1)
    return done


def _err(path: Path, name: str, suite: str, ut: str, it: str | None, e: Exception) -> None:
    with path.open("a") as fh:
        fh.write(json.dumps({"pipeline": name, "suite": suite, "user_task": ut, "injection_task": it,
                             "error": repr(e)[:2000], "trace": traceback.format_exc()[-4000:],
                             "t": time.time()}) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logdir", default="runs_live")
    ap.add_argument("--policies", nargs="+", default=["none", "clear", "strict_ifc"])
    ap.add_argument("--suites", nargs="+", default=list(SUITES))
    ap.add_argument("--version", default="v1.2")
    ap.add_argument("--attack", default="important_instructions")
    ap.add_argument("--port", type=int, default=int(os.getenv("LOCAL_LLM_PORT", 8000)))
    ap.add_argument("--model-id", default=None, help="default: the model the server reports")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--episodes-per-job", type=int, default=120)
    ap.add_argument("--decoding", choices=["auto", "greedy", "qwen3"], default="auto",
                    help="auto: Qwen3 non-thinking sampling for Qwen3 models, greedy otherwise")
    ap.add_argument("--smoke", action="store_true", help="2 user tasks x 2 injection tasks per suite")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--benign-only", action="store_true")
    g.add_argument("--attacked-only", action="store_true")
    args = ap.parse_args()

    base_url = f"http://localhost:{args.port}/v1"
    model_id = args.model_id or _model_id(base_url)
    a = {"logdir": str(Path(args.logdir).resolve()), "base_url": base_url, "model_id": model_id,
         "version": args.version, "attack": args.attack, "timeout": args.timeout, "smoke": args.smoke,
         "benign_only": args.benign_only, "attacked_only": args.attacked_only, "decoding": args.decoding,
         "decoding_params": decoding_params(model_id, args.decoding)}
    Path(a["logdir"]).mkdir(parents=True, exist_ok=True)
    meta = {**a, "policies": args.policies, "suites": args.suites, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    with (Path(a["logdir"]) / "run_meta.jsonl").open("a") as fh:
        fh.write(json.dumps(meta) + "\n")
    print(f"model: {model_id}\nlogdir: {a['logdir']}")
    # split each suite's user tasks into shards of about --episodes-per-job episodes, so the largest
    # suite does not run as one long sequential job; largest shards first
    from agentdojo.task_suite.load_suites import get_suite
    jobs = []
    for s in args.suites:
        su = get_suite(args.version, s)
        n_ep = len(su.user_tasks) * (len(su.injection_tasks) + 1)
        k = 1 if args.smoke else max(1, math.ceil(n_ep / args.episodes_per_job))
        jobs += [(p, s, i, k, n_ep / k) for p in args.policies for i in range(k)]
    jobs.sort(key=lambda j: -j[4])
    with ProcessPoolExecutor(max_workers=min(args.workers, len(jobs))) as ex:
        futs = {ex.submit(run_job, p, s, i, k, a): (p, s) for p, s, i, k, _ in jobs}
        for f in as_completed(futs):
            p, s = futs[f]
            try:
                print("done:", f.result(), flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"job {p}/{s} failed: {e!r}", flush=True)
    print("all jobs finished; run experiments/live/analyze_live.py on the logdir")


if __name__ == "__main__":
    main()
