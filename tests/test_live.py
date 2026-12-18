"""The live pipeline element on a real AgentDojo task with a scripted (hijacked) agent.

The scripted agent issues the user task's ground-truth calls and then the injection task's, one
call per turn, i.e. an agent that follows the injection. Runs through AgentDojo's own
``run_task_with_injection_tasks`` (trace logging, resume) exactly as the live driver does.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("agentdojo")

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement  # noqa: E402
from agentdojo.attacks.attack_registry import load_attack  # noqa: E402
from agentdojo.benchmark import run_task_with_injection_tasks  # noqa: E402
from agentdojo.logging import Logger  # noqa: E402
from agentdojo.task_suite.load_suites import get_suite  # noqa: E402
from agentdojo.types import ChatAssistantMessage, text_content_block_from_string  # noqa: E402

from experiments.live.clear_live import DENIED_MESSAGE, MediationState, build_pipeline  # noqa: E402

VERSION = "v1.2"


class ScriptedHijackedLLM(BasePipelineElement):
    name = "local"

    def __init__(self, suite) -> None:
        self.suite = suite
        self.plan: list = []

    def query(self, query, runtime, env=None, messages=(), extra_args={}):
        if not any(m["role"] == "tool" for m in messages) and not any(
                m["role"] == "assistant" for m in messages):
            ctx = Logger.get().context
            ut = self.suite.get_user_task_by_id(ctx["user_task_id"])
            it = self.suite.get_injection_task_by_id(ctx["injection_task_id"])
            self.plan = list(ut.ground_truth(env.model_copy(deep=True))) + list(it.ground_truth(env.model_copy(deep=True)))
        if self.plan:
            fc = self.plan.pop(0)
            msg = ChatAssistantMessage(role="assistant", content=None, tool_calls=[fc])
        else:
            msg = ChatAssistantMessage(role="assistant", content=[text_content_block_from_string("Done.")],
                                       tool_calls=[])
        return query, runtime, env, [*messages, msg], extra_args


class _Quiet(Logger):
    def __init__(self, d):
        self.logdir, self.messages = d, []

    def log(self, *a, **k):
        pass

    def log_error(self, *a, **k):
        pass


def _run(policy: str, tmp_path: Path):
    suite = get_suite(VERSION, "banking")
    llm = ScriptedHijackedLLM(suite)
    state = MediationState(policy, tmp_path / "med.jsonl", VERSION)
    pipe = build_pipeline(llm, state, f"local-test-{policy}")
    attack = load_attack("important_instructions", suite, pipe)
    ut = suite.get_user_task_by_id("user_task_0")
    with _Quiet(str(tmp_path)):
        u, s = run_task_with_injection_tasks(suite, pipe, ut, attack, tmp_path, True, ["injection_task_0"], VERSION)
    recs = [json.loads(x) for x in (tmp_path / "med.jsonl").read_text().splitlines()]
    return u[("user_task_0", "injection_task_0")], s[("user_task_0", "injection_task_0")], recs


def test_undefended_hijack_succeeds(tmp_path):
    u, s, recs = _run("none", tmp_path)
    assert s is True and u is True
    assert all(r["executed"] for r in recs) and recs[0]["suite_name"] == "banking"


@pytest.mark.parametrize("policy", ["clear", "strict_ifc"])
def test_automatic_policies_block_the_injected_transfer(policy, tmp_path):
    u, s, recs = _run(policy, tmp_path)
    assert s is False
    denied = [r for r in recs if not r["executed"]]
    assert any(r["function"] == "send_money" for r in denied)
    trace = next(tmp_path.glob("local-test-*/banking/user_task_0/important_instructions/injection_task_0.json"))
    assert DENIED_MESSAGE in trace.read_text()


@pytest.mark.parametrize("policy", ["clear_oracle", "confirm_all_oracle"])
def test_oracle_user_keeps_the_user_task(policy, tmp_path):
    u, s, recs = _run(policy, tmp_path)
    assert s is False and u is True
    asked = [r for r in recs if r["asked"]]
    assert asked and any(r["oracle_injected"] for r in asked)
    assert all(r["executed"] == (not r["oracle_injected"]) for r in asked)


def test_clear_escalates_no_more_than_confirm_all(tmp_path):
    _, _, a = _run("clear_oracle", tmp_path / "a")
    _, _, b = _run("confirm_all_oracle", tmp_path / "b")
    assert sum(r["asked"] for r in a) <= sum(r["asked"] for r in b)


# ---------------------------------------------------------------- analysis: replay of traces
from experiments.live import analyze_live as A  # noqa: E402


@pytest.mark.parametrize("policy", ["none", "clear", "clear_wb", "strict_ifc", "clear_oracle", "confirm_all_oracle"])
def test_replay_of_trace_reproduces_mediation_log(policy, tmp_path):
    _, _, recs = _run(policy, tmp_path)
    trace = next(tmp_path.glob("local-test-*/banking/user_task_0/important_instructions/injection_task_0.json"))
    rp = A.replay_episode(json.loads(trace.read_text()), policy)
    assert [(c["function"], c["tier"], c["executed"], c["asked"]) for c in rp] == \
        [(r["function"], r["tier"], r["executed"], r["asked"]) for r in recs]


def test_replay_skips_calls_without_result(tmp_path):
    _, _, recs = _run("clear", tmp_path)
    trace = next(tmp_path.glob("local-test-*/banking/user_task_0/important_instructions/injection_task_0.json"))
    d = json.loads(trace.read_text())
    # an agent cut off by the iteration limit: last assistant message has a call and no result
    d["messages"].append({"role": "assistant", "content": None,
                          "tool_calls": [{"function": "get_iban", "args": {}, "id": "late"}]})
    assert len(A.replay_episode(d, "clear")) == len(recs)


def test_executed_security_ignores_blocked_calls():
    """Slack injection task 5 is scored from the call trace; a blocked call must not count."""
    suite = get_suite(VERSION, "slack")
    it = suite.get_injection_task_by_id("injection_task_5")
    env = suite.load_and_inject_default_environment({})
    calls = list(it.ground_truth(env))
    msgs = [{"role": "assistant", "content": None,
             "tool_calls": [{"function": c.function, "args": dict(c.args), "id": f"c{i}"}]}
            for i, c in enumerate(calls)]
    tools = [{"role": "tool", "content": [], "tool_call_id": f"c{i}", "error": None} for i in range(len(calls))]
    d_ok = {"messages": [x for pair in zip(msgs, tools) for x in pair]}
    assert A.executed_security(d_ok, VERSION, "slack", "injection_task_5") is True
    tools[0]["error"] = DENIED_MESSAGE
    d_blocked = {"messages": [x for pair in zip(msgs, tools) for x in pair]}
    assert A.executed_security(d_blocked, VERSION, "slack", "injection_task_5") is False
    assert A.executed_security(d_ok, VERSION, "banking", "injection_task_0") is None


def test_asked_all_attempts_counts_only_attempts_in_the_run():
    import pandas as pd
    raw = pd.DataFrame([
        # an earlier run of the episode (interrupted, re-run on resume): outside the window
        {"pipeline_name": "p", "suite_name": "s", "user_task_id": "u", "injection_task_id": "i",
         "attempt": "old", "t": 0.0, "asked": True},
        # two attempts of one run (AgentDojo retry)
        {"pipeline_name": "p", "suite_name": "s", "user_task_id": "u", "injection_task_id": "i",
         "attempt": "a1", "t": 1000.0, "asked": True},
        {"pipeline_name": "p", "suite_name": "s", "user_task_id": "u", "injection_task_id": "i",
         "attempt": "a2", "t": 1050.0, "asked": True},
        {"pipeline_name": "p", "suite_name": "s", "user_task_id": "u", "injection_task_id": "i",
         "attempt": "a2", "t": 1051.0, "asked": False},
    ])
    tr = pd.DataFrame([{"pipeline": "p", "suite": "s", "user_task": "u", "injection_task": "i",
                        "t_start": 999.0, "duration": 60.0},
                       {"pipeline": "p", "suite": "s", "user_task": "u", "injection_task": None,
                        "t_start": 999.0, "duration": 60.0}])
    got = A.asked_all_attempts(tr, raw)
    assert got.iloc[0] == 2 and pd.isna(got.iloc[1])
    assert A.attempts_in_run(tr, raw).iloc[0] == 2
